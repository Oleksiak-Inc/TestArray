import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from './api/client';
import { useClickOutside } from './useClickOutside';
import { parseClipboardTable } from './SuiteBulkEditor';
import { VscAdd, VscChevronDown, VscChevronRight } from 'react-icons/vsc';

const PAGE_SIZE = 500;
const NULL_ENVIRONMENT_VALUE = Symbol('null environment value');

function shapeKey(version) {
  return version.environment_shape_id === null ||
    version.environment_shape_id === undefined
    ? 'none'
    : String(version.environment_shape_id);
}

function emptyEnvironment(shape) {
  const properties = shape?.properties || {};
  return Object.fromEntries(
    Object.entries(properties).map(([name, schema]) => {
      if (schema.default !== undefined) {
        const defaultIsNullable =
          schema.default === null &&
          ((Array.isArray(schema.type)
            ? schema.type
            : [schema.type]
          ).includes('null') ||
            schema.enum?.includes(null));
        return [
          name,
          defaultIsNullable
            ? NULL_ENVIRONMENT_VALUE
            : schema.enum
              ? JSON.stringify(schema.default)
              : String(schema.default),
        ];
      }
      return [name, ''];
    }),
  );
}

function environmentGroupsForSelection(suites, selectedCaseIds, selectedVersions) {
  const groups = new Map();
  suites.forEach((suite) => {
    suite.test_cases.forEach((testCase) => {
      if (!selectedCaseIds.has(testCase.id)) {
        return;
      }
      const versionId = selectedVersions[testCase.id] || testCase.tip_version.id;
      const version = testCase.versions.find((item) => item.id === versionId);
      if (!version) {
        return;
      }
      const key = shapeKey(version);
      if (!groups.has(key)) {
        groups.set(key, {
          key,
          shapeId: version.environment_shape_id,
          shape: version.environment_shape,
          versionIds: [],
        });
      }
      groups.get(key).versionIds.push(version.id);
    });
  });
  return [...groups.values()];
}

function parseEnvironment(contract, values, groupLabel) {
  const properties = contract?.properties || {};
  const required = new Set(contract?.required || []);
  const result = Object.create(null);

  Object.entries(properties).forEach(([name, schema]) => {
    const raw = values[name] ?? '';
    const isRequired = required.has(name);
    const types = Array.isArray(schema.type) ? schema.type : [schema.type];
    const type = types.find((item) => item !== 'null') || 'string';
    const nullable = types.includes('null');
    let parsed;

    if (raw === NULL_ENVIRONMENT_VALUE) {
      if (
        !nullable ||
        (Array.isArray(schema.enum) && !schema.enum.includes(null))
      ) {
        throw new Error(`${groupLabel}: ${name} cannot be null.`);
      }
      result[name] = null;
      return;
    }

    if (Array.isArray(schema.enum)) {
      if (raw === '') {
        if (!isRequired) {
          return;
        }
        throw new Error(`${groupLabel}: choose a value for ${name}.`);
      }
      try {
        parsed = JSON.parse(raw);
      } catch {
        throw new Error(`${groupLabel}: invalid value for ${name}.`);
      }
      if (parsed === null) {
        throw new Error(`${groupLabel}: ${name} cannot be null.`);
      }
      if (
        !schema.enum.some(
          (option) => JSON.stringify(option) === JSON.stringify(parsed),
        )
      ) {
        throw new Error(`${groupLabel}: choose a valid value for ${name}.`);
      }
      result[name] = parsed;
      return;
    }

    if (raw === '') {
      if (!isRequired) {
        return;
      }
      if (type === 'string') {
        result[name] = '';
        return;
      }
      throw new Error(`${groupLabel}: ${name} is required.`);
    }

    if (type === 'string') {
      parsed = raw;
    } else if (type === 'boolean') {
      if (raw !== 'true' && raw !== 'false') {
        throw new Error(`${groupLabel}: choose true or false for ${name}.`);
      }
      parsed = raw === 'true';
    } else if (type === 'number' || type === 'integer') {
      parsed = Number(raw);
      if (!Number.isFinite(parsed) || (type === 'integer' && !Number.isInteger(parsed))) {
        throw new Error(`${groupLabel}: enter a valid ${type} for ${name}.`);
      }
      const minimum = schema.minimum;
      if (minimum !== undefined && parsed < minimum) {
        throw new Error(`${groupLabel}: ${name} must be at least ${minimum}.`);
      }
      if (schema.maximum !== undefined && parsed > schema.maximum) {
        throw new Error(`${groupLabel}: ${name} must be at most ${schema.maximum}.`);
      }
    } else {
      throw new Error(`${groupLabel}: unsupported field type for ${name}.`);
    }
    result[name] = parsed;
  });

  return result;
}

export function ExcelFilter({ label, options, selectedValues, onChange }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const filterRef = useRef(null);
  const closeFilter = useCallback(() => setOpen(false), []);
  useClickOutside(filterRef, open, closeFilter);
  const allSelected =
    selectedValues === null ||
    (options.length > 0 && selectedValues.length === options.length);
  const selectedCount = allSelected ? options.length : selectedValues.length;
  const visibleOptions = options.filter((option) =>
    option.label.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  );

  const toggleOption = (value) => {
    const selected = new Set(
      allSelected ? options.map((option) => option.value) : selectedValues,
    );
    if (selected.has(value)) {
      selected.delete(value);
    } else {
      selected.add(value);
    }
    onChange([...selected]);
  };

  return (
    <div className="run-excel-filter" ref={filterRef}>
      <button
        className="run-excel-filter-trigger"
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        <span>{label}</span>
        <small>
          {allSelected ? 'ALL' : selectedCount}{' '}
          <VscChevronDown aria-hidden="true" />
        </small>
      </button>
      {open && (
        <div className="run-excel-filter-menu">
          <input
            type="search"
            aria-label={`Search ${label.toLocaleLowerCase()}`}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={`Search ${label.toLocaleLowerCase()}...`}
          />
          <label className="run-filter-option run-filter-select-all">
            <input
              type="checkbox"
              checked={allSelected}
              onChange={() => onChange(allSelected ? [] : null)}
            />
            <span>SELECT ALL</span>
          </label>
          <div className="run-filter-options">
            {visibleOptions.map((option) => (
              <label className="run-filter-option" key={option.value}>
                <input
                  type="checkbox"
                  checked={allSelected || selectedValues.includes(option.value)}
                  onChange={() => toggleOption(option.value)}
                />
                <span>{option.label}</span>
              </label>
            ))}
            {visibleOptions.length === 0 && (
              <p className="run-filter-empty">NO MATCHING OPTIONS</p>
            )}
          </div>
          <button
            className="run-filter-done"
            type="button"
            onClick={() => setOpen(false)}
          >
            DONE
          </button>
        </div>
      )}
    </div>
  );
}

function CreateRunPage() {
  const { projectId: projectIdParam, runId: runIdParam } = useParams();
  const projectId = Number(projectIdParam);
  const runId = runIdParam ? Number(runIdParam) : null;
  const isAddingToRun = runId !== null;
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [existingRun, setExistingRun] = useState(null);
  const [suites, setSuites] = useState([]);
  const [selectedCaseIds, setSelectedCaseIds] = useState(new Set());
  const [selectedVersions, setSelectedVersions] = useState({});
  const [expandedSuites, setExpandedSuites] = useState(new Set());
  const [expandedCases, setExpandedCases] = useState(new Set());
  const [suiteFilter, setSuiteFilter] = useState(null);
  const [categoryFilter, setCategoryFilter] = useState(null);
  const [caseFilter, setCaseFilter] = useState(null);
  const [runName, setRunName] = useState('');
  const [step, setStep] = useState(0);
  const [environmentGroups, setEnvironmentGroups] = useState([]);
  const [environmentsByShape, setEnvironmentsByShape] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let active = true;
    if (
      !Number.isInteger(projectId) ||
      projectId <= 0 ||
      (isAddingToRun && (!Number.isInteger(runId) || runId <= 0))
    ) {
      setError('The selected project is invalid.');
      setLoading(false);
      return () => {
        active = false;
      };
    }

    setLoading(true);
    setError('');
    const loadSuites = async () => {
      const result = [];
      for (let offset = 0; ; offset += PAGE_SIZE) {
        const page = await api.post('/test-suites/query', {
          queries: [{}],
          offset,
          limit: PAGE_SIZE,
        });
        result.push(...page);
        if (page.length < PAGE_SIZE) {
          return result;
        }
      }
    };

    const loadRun = isAddingToRun
      ? api.post('/runs/query', {
          queries: [{ run_id: [runId] }],
          offset: 0,
          limit: 1,
        })
      : Promise.resolve([]);
    Promise.all([
      api.post('/projects/query', {
        queries: [{ id: projectId }],
        offset: 0,
        limit: 1,
      }),
      loadSuites(),
      loadRun,
    ])
      .then(([projects, visibleSuites, matchingRuns]) => {
        if (!active) {
          return;
        }
        if (projects.length === 0) {
          setError('The selected project is unavailable.');
          return;
        }
        const selectedRun = isAddingToRun ? matchingRuns[0] : null;
        if (
          isAddingToRun &&
          (!selectedRun || selectedRun.project_id !== projectId)
        ) {
          setError('The selected run is unavailable for this project.');
          return;
        }
        if (selectedRun?.done_at) {
          setError('Executions cannot be added to a closed run.');
          return;
        }
        setProject(projects[0]);
        setExistingRun(selectedRun);
        if (selectedRun) {
          setRunName(selectedRun.name);
        }
        const projectSuites = visibleSuites.filter(
          (suite) => suite.project_id === null || suite.project_id === projectId,
        );
        setSuites(projectSuites);
        setSelectedVersions(
          Object.fromEntries(
            projectSuites.flatMap((suite) =>
              suite.test_cases.map((testCase) => [
                testCase.id,
                testCase.tip_version.id,
              ]),
            ),
          ),
        );
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || 'Unable to load run setup data.');
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [isAddingToRun, projectId, retryKey, runId]);

  const filteredSuites = useMemo(() => {
    return suites
      .filter(
        (suite) =>
          suiteFilter === null || suiteFilter.includes(suite.id),
      )
      .map((suite) => {
        const visibleCategories = suite.categories
          .filter(
            (category) =>
              categoryFilter === null ||
              categoryFilter.includes(category.name),
          )
          .map((category) => {
            const categoryCases = suite.test_cases.filter(
              (testCase) =>
                testCase.category_id === category.id &&
                (caseFilter === null ||
                  caseFilter.includes(
                    testCase.tip_version.name || `TEST CASE ${testCase.id}`,
                  )),
            );
            const visibleCases = categoryCases;
            return { ...category, visibleCases };
          })
          .filter(
            (category) =>
              category.visibleCases.length > 0 || caseFilter === null,
          );
        return { ...suite, visibleCategories };
      })
      .filter(
        (suite) =>
          suite.visibleCategories.length > 0 ||
          (categoryFilter === null && caseFilter === null),
      );
  }, [caseFilter, categoryFilter, suiteFilter, suites]);

  const suiteFilterOptions = useMemo(
    () => suites.map((suite) => ({ value: suite.id, label: suite.name })),
    [suites],
  );
  const allCaseIds = useMemo(
    () =>
      suites.flatMap((suite) =>
        suite.test_cases.map((testCase) => testCase.id),
      ),
    [suites],
  );
  const selectedCaseCount = allCaseIds.filter((id) =>
    selectedCaseIds.has(id),
  ).length;
  const categoryFilterOptions = useMemo(
    () => {
      const names = new Set(
        suites.flatMap((suite) =>
          suite.categories.map((category) => category.name),
        ),
      );
      return [...names].map((name) => ({ value: name, label: name }));
    },
    [suites],
  );
  const caseFilterOptions = useMemo(
    () => {
      const names = new Set(
        suites.flatMap((suite) =>
          suite.test_cases.map(
            (testCase) =>
              testCase.tip_version.name || `TEST CASE ${testCase.id}`,
          ),
        ),
      );
      return [...names].map((name) => ({ value: name, label: name }));
    },
    [suites],
  );

  const toggleSetValue = (setter, id) =>
    setter((current) => {
      const updated = new Set(current);
      if (updated.has(id)) {
        updated.delete(id);
      } else {
        updated.add(id);
      }
      return updated;
    });

  const toggleCase = (testCaseId) => {
    setSelectedCaseIds((current) => {
      const updated = new Set(current);
      if (updated.has(testCaseId)) {
        updated.delete(testCaseId);
      } else {
        updated.add(testCaseId);
      }
      return updated;
    });
  };

  const toggleSuiteCases = (suite) => {
    const caseIds = suite.test_cases.map((testCase) => testCase.id);
    const allSelected =
      caseIds.length > 0 && caseIds.every((id) => selectedCaseIds.has(id));
    setSelectedCaseIds((current) => {
      const updated = new Set(current);
      caseIds.forEach((id) => {
        if (allSelected) {
          updated.delete(id);
        } else {
          updated.add(id);
        }
      });
      return updated;
    });
  };

  const toggleCategoryCases = (testCases) => {
    const caseIds = testCases.map((testCase) => testCase.id);
    const allSelected =
      caseIds.length > 0 && caseIds.every((id) => selectedCaseIds.has(id));
    setSelectedCaseIds((current) => {
      const updated = new Set(current);
      caseIds.forEach((id) => {
        if (allSelected) {
          updated.delete(id);
        } else {
          updated.add(id);
        }
      });
      return updated;
    });
  };

  const toggleAllCases = () => {
    const allSelected =
      allCaseIds.length > 0 &&
      allCaseIds.every((id) => selectedCaseIds.has(id));
    setSelectedCaseIds(allSelected ? new Set() : new Set(allCaseIds));
  };

  const continueToEnvironments = () => {
    if (selectedCaseIds.size === 0) {
      setError('Select at least one test case to continue.');
      return;
    }
    if (!isAddingToRun && !runName.trim()) {
      setError('Enter a run name to continue.');
      return;
    }
    const groups = environmentGroupsForSelection(
      suites,
      selectedCaseIds,
      selectedVersions,
    );
    if (groups.some((group) => group.shapeId !== null && !group.shape)) {
      setError('A selected version has a missing environment shape.');
      return;
    }
    setEnvironmentsByShape((current) => {
      const next = { ...current };
      groups.forEach((group) => {
        if (!next[group.key]) {
          next[group.key] = [emptyEnvironment(group.shape)];
        }
      });
      return next;
    });
    setEnvironmentGroups(groups);
    setError('');
    setStep(1);
  };

  const updateEnvironmentValue = (groupKey, environmentIndex, name, value) => {
    setEnvironmentsByShape((current) => ({
      ...current,
      [groupKey]: current[groupKey].map((environment, index) =>
        index === environmentIndex
          ? { ...environment, [name]: value }
          : environment,
      ),
    }));
  };

  const addEnvironment = (group) => {
    setEnvironmentsByShape((current) => ({
      ...current,
      [group.key]: [
        ...current[group.key],
        emptyEnvironment(group.shape),
      ],
    }));
  };

  const removeEnvironment = (groupKey, environmentIndex) => {
    setEnvironmentsByShape((current) => ({
      ...current,
      [groupKey]: current[groupKey].filter(
        (_, index) => index !== environmentIndex,
      ),
    }));
  };

  const pasteEnvironmentTable = (
    group,
    startRow,
    startField,
    event,
  ) => {
    const clipboardText = event.clipboardData?.getData('text');
    if (
      !clipboardText ||
      (!clipboardText.includes('\t') &&
        !clipboardText.includes('\n') &&
        !clipboardText.includes('\r'))
    ) {
      return;
    }

    event.preventDefault();
    const rows = parseClipboardTable(clipboardText);
    const fields = Object.entries(group.shape.properties || {});

    setEnvironmentsByShape((current) => {
      const environments = [...(current[group.key] || [])];
      while (environments.length < startRow + rows.length) {
        environments.push(emptyEnvironment(group.shape));
      }

      rows.forEach((pastedRow, rowOffset) => {
        const environmentIndex = startRow + rowOffset;
        const nextValues = { ...environments[environmentIndex] };
        pastedRow.forEach((text, columnOffset) => {
          const field = fields[startField + columnOffset];
          if (!field) {
            return;
          }
          const [name, schema] = field;
          let value = text;
          if (Array.isArray(schema.enum)) {
            let matchIndex = schema.enum.findIndex(
              (option) => JSON.stringify(option) === text,
            );
            if (matchIndex === -1) {
              matchIndex = schema.enum.findIndex(
                (option) => String(option) === text,
              );
            }
            if (matchIndex === -1) {
              return;
            }
            const match = schema.enum[matchIndex];
            value =
              match === null
                ? NULL_ENVIRONMENT_VALUE
                : JSON.stringify(match);
          } else {
            const types = Array.isArray(schema.type)
              ? schema.type
              : [schema.type];
            const type = types.find((item) => item !== 'null');
            if (type === 'boolean') {
              const normalized = text.trim().toLocaleLowerCase();
              if (normalized === 'true' || normalized === 'false') {
                value = normalized;
              }
            }
          }
          nextValues[name] = value;
        });
        environments[environmentIndex] = nextValues;
      });

      return { ...current, [group.key]: environments };
    });
  };

  const createRun = async () => {
    const trimmedRunName = runName.trim();
    if (!isAddingToRun && !trimmedRunName) {
      setError('Enter a run name to continue.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      if (
        environmentGroups.some(
          (group) => (environmentsByShape[group.key] || []).length === 0,
        )
      ) {
        throw new Error(
          'Add at least one environment for every selected shape.',
        );
      }

      const environments = [];
      const groups = environmentGroups.map((group) => {
        const groupEnvironments = environmentsByShape[group.key] || [];
        const environmentIndices = groupEnvironments.map((values) => {
          const index = environments.length;
          environments.push({
            data: group.shape
              ? parseEnvironment(
                  group.shape,
                  values,
                  `Environment shape ${group.shapeId}`,
                )
              : null,
          });
          return index;
        });
        return {
          environment_indices: environmentIndices,
          test_case_version_ids: group.versionIds,
        };
      });

      const response = isAddingToRun
        ? await api.post('/runs/populate', {
            run_id: existingRun.id,
            environments,
            groups,
          })
        : await api.post('/runs', {
            run: { name: trimmedRunName, project_id: projectId },
            environments,
            groups,
          });
      if (
        !Array.isArray(response) ||
        (isAddingToRun
          ? response[0]?.run_id !== existingRun.id
          : !response[0]?.id)
      ) {
        throw new Error(
          isAddingToRun
            ? 'Adding executions returned an invalid response.'
            : 'Run creation returned an invalid response.',
        );
      }
      navigate(`/projects/${projectId}`, { replace: true });
    } catch (requestError) {
      setError(
        requestError.message ||
          (isAddingToRun
            ? 'Unable to add executions to the run.'
            : 'Unable to create the run.'),
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handlePrimaryAction = () => {
    if (step === 0) {
      continueToEnvironments();
    } else {
      createRun();
    }
  };

  return (
    <main className="dashboard-container create-run-page">
      <button
        className="project-form-back"
        type="button"
        onClick={() => navigate(`/projects/${projectId}`)}
      >
        &lt; BACK TO PROJECT RUNS
      </button>
      <header className="dashboard-heading create-run-heading">
        <div>
          <p className="eyebrow">
            {isAddingToRun
              ? 'TEST EXECUTION / ADD TEST CASES'
              : 'TEST EXECUTION / CREATE RUN'}
          </p>
          <h2>{project?.name || 'NEW RUN'}</h2>
          {project && <p className="project-runs-client">{project.client_name}</p>}
        </div>
      </header>

      {loading && <p className="table-message">LOADING RUN SETUP...</p>}
      {error && (
        <div className="table-message error-message" role="alert">
          <span>{error}</span>
          {!project && !loading && (
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => setRetryKey((key) => key + 1)}
            >
              RETRY
            </button>
          )}
        </div>
      )}
      {!loading && project && (
        <>
          <div className="run-wizard-top">
            {isAddingToRun ? (
              <p className="run-name-field">
                ADDING EXECUTIONS TO <strong>{existingRun?.name}</strong>
              </p>
            ) : (
              <label className="run-name-field">
                RUN NAME
                <input
                  maxLength={255}
                  value={runName}
                  disabled={submitting}
                  onChange={(event) => setRunName(event.target.value)}
                  placeholder="Enter a run name"
                />
              </label>
            )}
            <div className="run-wizard-step" aria-live="polite">
              STEP {step + 1} OF 2 — {step === 0 ? 'SELECT TESTS' : 'ENVIRONMENTS'}
            </div>
          </div>

          {step === 0 ? (
            <section className="run-wizard-section" aria-label="Select test cases">
              <div className="run-selection-toolbar">
                <label className="run-global-select">
                  <input
                    type="checkbox"
                    checked={
                      allCaseIds.length > 0 &&
                      selectedCaseCount === allCaseIds.length
                    }
                    ref={(element) => {
                      if (element) {
                        element.indeterminate =
                          selectedCaseCount > 0 &&
                          selectedCaseCount < allCaseIds.length;
                      }
                    }}
                    disabled={allCaseIds.length === 0}
                    onChange={toggleAllCases}
                  />
                  <span>
                    SELECT ALL SUITES
                    <small>
                      {selectedCaseCount}/{allCaseIds.length} CASES
                    </small>
                  </span>
                </label>
                <div className="run-excel-filters">
                  <ExcelFilter
                    label="TEST SUITES"
                    options={suiteFilterOptions}
                    selectedValues={suiteFilter}
                    onChange={setSuiteFilter}
                  />
                  <ExcelFilter
                    label="CATEGORIES"
                    options={categoryFilterOptions}
                    selectedValues={categoryFilter}
                    onChange={setCategoryFilter}
                  />
                  <ExcelFilter
                    label="TEST CASES"
                    options={caseFilterOptions}
                    selectedValues={caseFilter}
                    onChange={setCaseFilter}
                  />
                </div>
              </div>
              {suites.length === 0 ? (
                <p className="table-message">
                  NO TEST SUITES ARE AVAILABLE FOR THIS PROJECT
                </p>
              ) : filteredSuites.length === 0 ? (
                <p className="table-message">NO MATCHING TEST SUITES OR CASES</p>
              ) : (
                <div className="run-suite-list">
                  {filteredSuites.map((suite) => {
                    const allCases = suite.test_cases;
                    const selectedCount = allCases.filter((testCase) =>
                      selectedCaseIds.has(testCase.id),
                    ).length;
                    return (
                      <section className="run-suite" key={suite.id}>
                        <div className="run-suite-heading">
                          <input
                            type="checkbox"
                            aria-label={`Select all test cases in ${suite.name}`}
                            checked={
                              allCases.length > 0 &&
                              selectedCount === allCases.length
                            }
                            ref={(element) => {
                              if (element) {
                                element.indeterminate =
                                  selectedCount > 0 &&
                                  selectedCount < allCases.length;
                              }
                            }}
                            disabled={allCases.length === 0}
                            onChange={() => toggleSuiteCases(suite)}
                          />
                          <button
                            className="run-expand-button run-suite-expand"
                            type="button"
                            aria-expanded={expandedSuites.has(suite.id)}
                            onClick={() =>
                              toggleSetValue(setExpandedSuites, suite.id)
                            }
                          >
                            {expandedSuites.has(suite.id) ? (
                              <VscChevronDown aria-hidden="true" />
                            ) : (
                              <VscChevronRight aria-hidden="true" />
                            )}
                            <strong>{suite.name}</strong>
                            <span className="run-selection-count">
                              {selectedCount}/{allCases.length} CASES
                            </span>
                          </button>
                        </div>
                        {expandedSuites.has(suite.id) && (
                          <div className="run-suite-content">
                            {suite.visibleCategories.map((category) => {
                              const categoryCases = suite.test_cases.filter(
                                (testCase) =>
                                  testCase.category_id === category.id,
                              );
                              const selectedCategoryCount =
                                categoryCases.filter((testCase) =>
                                  selectedCaseIds.has(testCase.id),
                                ).length;
                              return (
                                <section
                                  className="run-category"
                                  key={category.id}
                                >
                                  <div className="run-category-heading">
                                    <input
                                      type="checkbox"
                                      aria-label={`Select all test cases in ${category.name}`}
                                      checked={
                                        categoryCases.length > 0 &&
                                        selectedCategoryCount ===
                                          categoryCases.length
                                      }
                                      ref={(element) => {
                                        if (element) {
                                          element.indeterminate =
                                            selectedCategoryCount > 0 &&
                                            selectedCategoryCount <
                                              categoryCases.length;
                                        }
                                      }}
                                      disabled={categoryCases.length === 0}
                                      onChange={() =>
                                        toggleCategoryCases(categoryCases)
                                      }
                                    />
                                    <h3>{category.name}</h3>
                                  </div>
                                  {category.visibleCases.map((testCase) => (
                                    <div
                                      className="run-test-case"
                                      key={testCase.id}
                                    >
                                      <input
                                        type="checkbox"
                                        checked={selectedCaseIds.has(testCase.id)}
                                        aria-label={`Select ${testCase.tip_version.name || `test case ${testCase.id}`}`}
                                        onChange={() => toggleCase(testCase.id)}
                                      />
                                      <button
                                        className="run-expand-button run-case-expand"
                                        type="button"
                                        aria-expanded={expandedCases.has(testCase.id)}
                                        onClick={() =>
                                          toggleSetValue(
                                            setExpandedCases,
                                            testCase.id,
                                          )
                                        }
                                      >
                                        {expandedCases.has(testCase.id) ? (
                                          <VscChevronDown aria-hidden="true" />
                                        ) : (
                                          <VscChevronRight aria-hidden="true" />
                                        )}
                                        <span>
                                          {testCase.tip_version.name ||
                                            `TEST CASE ${testCase.id}`}
                                        </span>
                                      </button>
                                      {expandedCases.has(testCase.id) && (
                                        <div className="run-version-list">
                                          {testCase.versions.map(
                                            (version, index) => (
                                              <label
                                                className="run-version-option"
                                                key={version.id}
                                              >
                                                <input
                                                  type="radio"
                                                  name={`test-case-version-${testCase.id}`}
                                                  value={version.id}
                                                  checked={
                                                    Number(
                                                      selectedVersions[testCase.id],
                                                    ) === version.id
                                                  }
                                                  onChange={() =>
                                                    setSelectedVersions(
                                                      (current) => ({
                                                        ...current,
                                                        [testCase.id]: version.id,
                                                      }),
                                                    )
                                                  }
                                                />
                                                <span>
                                                  <strong>
                                                    {version.name ||
                                                      `VERSION ${index + 1}`}
                                                  </strong>
                                                  <small>
                                                    VERSION {index + 1}
                                                    {version.id ===
                                                    testCase.tip_version.id
                                                      ? ' · TIP'
                                                      : ''}
                                                  </small>
                                                </span>
                                              </label>
                                            ),
                                          )}
                                        </div>
                                      )}
                                    </div>
                                  ))}
                                </section>
                              );
                            })}
                          </div>
                        )}
                      </section>
                    );
                  })}
                </div>
              )}
            </section>
          ) : (
            <section className="run-wizard-section" aria-label="Set environments">
              <p className="run-environment-intro">
                Add one or more environment snapshots for each selected shape.
                Every selected version in a shape group will run against each
                environment in that group.
              </p>
              {environmentGroups.map((group) => {
                const environments = environmentsByShape[group.key] || [];
                const properties = group.shape?.properties || {};
                const required = new Set(group.shape?.required || []);
                return (
                  <section className="run-environment-group" key={group.key}>
                    <header>
                      <div>
                        <p className="eyebrow">ENVIRONMENT SHAPE</p>
                        <h3>
                          {group.shapeId === null
                            ? 'NO ENVIRONMENT REQUIRED'
                            : `SHAPE ${group.shapeId}`}
                        </h3>
                        <p>
                          {group.versionIds.length} selected test case
                          {group.versionIds.length === 1 ? '' : 's'}
                        </p>
                      </div>
                      {group.shape && (
                        <button
                          className="technical-button technical-button-secondary"
                          type="button"
                          disabled={submitting}
                          onClick={() => addEnvironment(group)}
                        >
                          <VscAdd aria-hidden="true" /> ADD ENVIRONMENT
                        </button>
                      )}
                    </header>
                    {!group.shape ? (
                      <p className="run-no-environment">
                        These versions do not define an environment shape. Their
                        executions will be created without environment data.
                      </p>
                    ) : (
                      <div className="run-environment-table-wrap">
                        <table className="run-environment-table">
                          <thead>
                            <tr>
                              <th scope="col">ENVIRONMENT</th>
                              {Object.entries(properties).map(
                                ([fieldName, schema]) => (
                                  <th scope="col" key={fieldName}>
                                    {fieldName}
                                    {required.has(fieldName) && (
                                      <small> · REQUIRED</small>
                                    )}
                                    {schema['x-mutability'] === 'immutable' && (
                                      <small> · IMMUTABLE</small>
                                    )}
                                  </th>
                                ),
                              )}
                              <th scope="col">REMOVE</th>
                            </tr>
                          </thead>
                          <tbody>
                            {environments.length === 0 && (
                              <tr>
                                <td
                                  className="run-environment-empty"
                                  colSpan={Object.keys(properties).length + 2}
                                >
                                  NO ENVIRONMENTS — ADD A ROW TO CONTINUE
                                </td>
                              </tr>
                            )}
                            {environments.map((values, environmentIndex) => (
                              <tr key={`${group.key}-${environmentIndex}`}>
                                <th scope="row">
                                  ENVIRONMENT {environmentIndex + 1}
                                </th>
                                {Object.entries(properties).map(
                                  ([fieldName, schema], fieldIndex) => {
                                    const fieldTypes = Array.isArray(schema.type)
                                      ? schema.type
                                      : [schema.type];
                                    const fieldType =
                                      fieldTypes.find(
                                        (type) => type !== 'null',
                                      ) || 'string';
                                    const nullable =
                                      fieldTypes.includes('null');
                                    const value = values[fieldName] ?? '';
                                    const nullSelected =
                                      value === NULL_ENVIRONMENT_VALUE;
                                    const fieldId = `run-env-${group.key}-${environmentIndex}-${fieldName}`;
                                    const updateValue = (nextValue) =>
                                      updateEnvironmentValue(
                                        group.key,
                                        environmentIndex,
                                        fieldName,
                                        nextValue,
                                      );
                                    const handlePaste = (event) =>
                                      pasteEnvironmentTable(
                                        group,
                                        environmentIndex,
                                        fieldIndex,
                                        event,
                                      );
                                    return (
                                      <td key={fieldName}>
                                        {Array.isArray(schema.enum) ? (
                                          <div className="run-environment-cell-input">
                                            <select
                                              id={fieldId}
                                              aria-label={`Environment ${environmentIndex + 1} ${fieldName}`}
                                              value={nullSelected ? '' : value}
                                              disabled={submitting}
                                              onPaste={handlePaste}
                                              onChange={(event) =>
                                                updateValue(event.target.value)
                                              }
                                            >
                                              <option value="">SELECT VALUE</option>
                                              {schema.enum
                                                .filter((option) => option !== null)
                                                .map((option, index) => (
                                                  <option
                                                    key={`${fieldName}-${index}`}
                                                    value={JSON.stringify(option)}
                                                  >
                                                    {String(option)}
                                                  </option>
                                                ))}
                                            </select>
                                            {nullable &&
                                              schema.enum.includes(null) && (
                                                <label>
                                                  <input
                                                    type="checkbox"
                                                    checked={nullSelected}
                                                    disabled={submitting}
                                                    onChange={(event) =>
                                                      updateValue(
                                                        event.target.checked
                                                          ? NULL_ENVIRONMENT_VALUE
                                                          : '',
                                                      )
                                                    }
                                                  />
                                                  NULL
                                                </label>
                                              )}
                                          </div>
                                        ) : fieldType === 'boolean' ? (
                                          <div className="run-environment-cell-input">
                                            <select
                                              id={fieldId}
                                              aria-label={`Environment ${environmentIndex + 1} ${fieldName}`}
                                              value={nullSelected ? '' : value}
                                              disabled={submitting}
                                              onPaste={handlePaste}
                                              onChange={(event) =>
                                                updateValue(event.target.value)
                                              }
                                            >
                                              <option value="">SELECT VALUE</option>
                                              <option value="true">TRUE</option>
                                              <option value="false">FALSE</option>
                                            </select>
                                            {nullable && (
                                              <label>
                                                <input
                                                  type="checkbox"
                                                  checked={nullSelected}
                                                  disabled={submitting}
                                                  onChange={(event) =>
                                                    updateValue(
                                                      event.target.checked
                                                        ? NULL_ENVIRONMENT_VALUE
                                                        : '',
                                                    )
                                                  }
                                                />
                                                NULL
                                              </label>
                                            )}
                                          </div>
                                        ) : (
                                          <div className="run-environment-cell-input">
                                            {fieldType === 'integer' ? (
                                              <div className="run-integer-control">
                                                <button
                                                  className="run-integer-step"
                                                  type="button"
                                                  aria-label={`Decrease ${fieldName}`}
                                                  disabled={
                                                    submitting ||
                                                    nullSelected ||
                                                    (schema.minimum !== undefined &&
                                                      value !== '' &&
                                                      Number(value) <=
                                                        schema.minimum)
                                                  }
                                                  onClick={() => {
                                                    const current =
                                                      value === ''
                                                        ? schema.minimum ?? 0
                                                        : Number(value);
                                                    const next = Math.max(
                                                      schema.minimum ?? -Infinity,
                                                      Math.min(
                                                        schema.maximum ?? Infinity,
                                                        current - 1,
                                                      ),
                                                    );
                                                    updateValue(
                                                      String(next),
                                                    );
                                                  }}
                                                >
                                                  −
                                                </button>
                                                <input
                                                  id={fieldId}
                                                  aria-label={`Environment ${environmentIndex + 1} ${fieldName}`}
                                                  disabled={
                                                    submitting || nullSelected
                                                  }
                                                  type="number"
                                                  min={schema.minimum}
                                                  max={schema.maximum}
                                                  step="1"
                                                  value={
                                                    nullSelected ? '' : value
                                                  }
                                                  onPaste={handlePaste}
                                                  onChange={(event) =>
                                                    updateValue(
                                                      event.target.value,
                                                    )
                                                  }
                                                  onBlur={(event) => {
                                                    if (event.target.value === '') {
                                                      return;
                                                    }
                                                    const entered = Number(
                                                      event.target.value,
                                                    );
                                                    if (
                                                      schema.minimum !== undefined &&
                                                      Number.isInteger(entered) &&
                                                      entered < schema.minimum
                                                    ) {
                                                      updateValue(
                                                        String(schema.minimum),
                                                      );
                                                    } else if (
                                                      schema.maximum !==
                                                        undefined &&
                                                      Number.isInteger(entered) &&
                                                      entered > schema.maximum
                                                    ) {
                                                      updateValue(
                                                        String(schema.maximum),
                                                      );
                                                    }
                                                  }}
                                                />
                                                <button
                                                  className="run-integer-step"
                                                  type="button"
                                                  aria-label={`Increase ${fieldName}`}
                                                  disabled={
                                                    submitting ||
                                                    nullSelected ||
                                                    (schema.maximum !==
                                                      undefined &&
                                                      value !== '' &&
                                                      Number(value) >=
                                                        schema.maximum)
                                                  }
                                                  onClick={() => {
                                                    const current =
                                                      value === ''
                                                        ? (schema.minimum ?? 0) - 1
                                                        : Number(value);
                                                    const next = Math.max(
                                                      schema.minimum ?? -Infinity,
                                                      Math.min(
                                                        schema.maximum ?? Infinity,
                                                        current + 1,
                                                      ),
                                                    );
                                                    updateValue(
                                                      String(next),
                                                    );
                                                  }}
                                                >
                                                  +
                                                </button>
                                              </div>
                                            ) : (
                                              <input
                                                id={fieldId}
                                                aria-label={`Environment ${environmentIndex + 1} ${fieldName}`}
                                                disabled={
                                                  submitting || nullSelected
                                                }
                                                type={
                                                  fieldType === 'number'
                                                    ? 'number'
                                                    : 'text'
                                                }
                                                min={schema.minimum}
                                                max={schema.maximum}
                                                step="any"
                                                value={
                                                  nullSelected ? '' : value
                                                }
                                                onPaste={handlePaste}
                                                onChange={(event) =>
                                                  updateValue(event.target.value)
                                                }
                                              />
                                            )}
                                            {nullable && (
                                              <label>
                                                <input
                                                  type="checkbox"
                                                  checked={nullSelected}
                                                  disabled={submitting}
                                                  onChange={(event) =>
                                                    updateValue(
                                                      event.target.checked
                                                        ? NULL_ENVIRONMENT_VALUE
                                                        : '',
                                                    )
                                                  }
                                                />
                                                NULL
                                              </label>
                                            )}
                                          </div>
                                        )}
                                      </td>
                                    );
                                  },
                                )}
                                <td>
                                  <button
                                    className="run-environment-remove"
                                    type="button"
                                    disabled={submitting}
                                    aria-label={`Remove environment ${environmentIndex + 1}`}
                                    title={`Remove environment ${environmentIndex + 1}`}
                                    onClick={() =>
                                      removeEnvironment(
                                        group.key,
                                        environmentIndex,
                                      )
                                    }
                                  >
                                    ×
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                );
              })}
            </section>
          )}

          <div className="run-wizard-actions">
            {step === 1 && (
              <button
                className="technical-button technical-button-secondary"
                type="button"
                disabled={submitting}
                onClick={() => {
                  setError('');
                  setStep(0);
                }}
              >
                BACK
              </button>
            )}
            <button
              className="technical-button"
              type="button"
                disabled={
                submitting ||
                (step === 0 &&
                    (selectedCaseIds.size === 0 ||
                      (!isAddingToRun && !runName.trim()))) ||
                  (step === 1 && environmentGroups.length === 0)
                }
              onClick={handlePrimaryAction}
            >
              {submitting
                ? isAddingToRun
                  ? 'ADDING...'
                  : 'CREATING...'
                : step === 0
                  ? 'NEXT: ENVIRONMENTS'
                  : isAddingToRun
                    ? 'ADD TO RUN'
                    : 'CREATE RUN'}
            </button>
          </div>
        </>
      )}
    </main>
  );
}

export default CreateRunPage;
