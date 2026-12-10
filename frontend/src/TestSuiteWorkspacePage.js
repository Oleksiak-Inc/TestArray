import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { VscAdd, VscArrowLeft, VscClose, VscEdit, VscInfo, VscSave } from 'react-icons/vsc';
import { api } from './api/client';
import {
  CategoryBulkDialog,
  parseClipboardTable,
  SuiteComboBox,
} from './SuiteBulkEditor';
import {
  CatalogResourceDialog,
  serializeSteps,
  StepListEditor,
} from './TestCaseCreationDialog';

const PAGE_SIZE = 500;
const CREATE_BATCH_SIZE = 25;
const CASE_COLUMNS = [
  'name',
  'category',
  'description',
  'steps',
  'expectedResult',
  'statusSet',
  'shape',
];
const CASE_COLUMN_LABELS = {
  name: 'Name',
  category: 'Category',
  description: 'Description',
  steps: 'Steps',
  expectedResult: 'Expected result',
  statusSet: 'Status set',
  shape: 'Environment shape',
};

function emptyDraft(id) {
  return {
    id,
    name: '',
    category: '',
    description: '',
    steps: '',
    expectedResult: '',
    statusSet: '',
    shape: '',
  };
}

async function loadPages(path) {
  const rows = [];
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await api.post(path, {
      queries: [{}],
      offset,
      limit: PAGE_SIZE,
    });
    rows.push(...page);
    if (page.length < PAGE_SIZE) {
      return rows;
    }
  }
}

async function loadVisibleSuite(suiteId) {
  const suites = [];
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await api.post('/test-suites/query', {
      queries: [{ test_suite_id: [Number(suiteId)] }],
      offset,
      limit: PAGE_SIZE,
    });
    suites.push(...page);
    if (page.length < PAGE_SIZE) {
      break;
    }
  }
  return suites.find((item) => item.id === Number(suiteId)) || null;
}

function versionToEditRow(testCase) {
  const version = testCase.tip_version;
  return {
    name: version.name || '',
    description: version.description || '',
    steps: version.steps || '',
    expectedResult: version.expected_result || '',
    statusSet: String(testCase.status_set_id),
    shape: version.environment_shape_id == null
      ? ''
      : String(version.environment_shape_id),
  };
}

function parseStepsText(text) {
  const markerStyles = { 1: 'letters', 2: 'bullets' };
  const steps = text.split(/\r?\n/).map((line, index) => {
    const match = line.match(/^([ \t]*)(?:\d+[.)]|[a-z]+[.)]|[•◦])\s*(.*)$/i);
    const indent = Math.min(2, Math.floor((match?.[1].length || 0) / 4));
    if (match && indent > 0) {
      markerStyles[indent] = /^[a-z]+[.)]$/i.test(match[0].trim().split(/\s+/, 1)[0])
        ? 'letters'
        : 'bullets';
    }
    return {
      id: index + 1,
      text: match ? match[2] : line.trim(),
      indent,
    };
  });
  return {
    steps: steps.length ? steps : [{ id: 1, text: '', indent: 0 }],
    markerStyles,
  };
}

function caseCreatePayload(row, category, statusSet, shape) {
  return {
    category_id: category.id,
    status_set_id: statusSet.id,
    initial_version: {
      name: row.name.trim(),
      description: row.description.trim() || null,
      steps: row.steps.trim() || null,
      expected_result: row.expectedResult.trim() || null,
      environment_shape_id: shape?.id ?? null,
    },
  };
}

function TestSuiteWorkspacePage() {
  const { suiteId } = useParams();
  const navigate = useNavigate();
  const [suite, setSuite] = useState(null);
  const [loading, setLoading] = useState(true);
  const [suiteError, setSuiteError] = useState('');
  const [projects, setProjects] = useState([]);
  const [projectError, setProjectError] = useState('');
  const [statusSets, setStatusSets] = useState([]);
  const [shapes, setShapes] = useState([]);
  const [optionsLoading, setOptionsLoading] = useState(true);
  const [optionsError, setOptionsError] = useState('');
  const [draftRows, setDraftRows] = useState([]);
  const [rowErrors, setRowErrors] = useState({});
  const [editingCaseId, setEditingCaseId] = useState(null);
  const [editRow, setEditRow] = useState(null);
  const [editError, setEditError] = useState('');
  const [editSaving, setEditSaving] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveProgress, setSaveProgress] = useState('');
  const [saveError, setSaveError] = useState('');
  const [showCategoryDialog, setShowCategoryDialog] = useState(false);
  const [categoryDialogInitialNames, setCategoryDialogInitialNames] = useState([]);
  const [resourceKind, setResourceKind] = useState('');
  const [expandedCases, setExpandedCases] = useState(() => new Set());
  const [detailedEditor, setDetailedEditor] = useState(null);
  const [detailedSteps, setDetailedSteps] = useState([]);
  const [markerStyles, setMarkerStyles] = useState({ 1: 'letters', 2: 'bullets' });
  const nextRowId = useRef(1);
  const hasUnsavedChanges = draftRows.length > 0 || editingCaseId !== null;
  const visibleSuiteId = suite?.id;
  const suiteProjectId = suite?.project_id;

  useEffect(() => {
    if (!hasUnsavedChanges) return undefined;
    const message = 'Leave this suite? Unsaved test case changes will be lost.';
    const warnBeforeLeave = (event) => {
      event.preventDefault();
      event.returnValue = '';
    };
    const confirmInternalNavigation = (event) => {
      if (!(event.target instanceof Element)) return;
      const link = event.target.closest('a[href]');
      if (
        !link ||
        link.target === '_blank' ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      ) return;
      const destination = new URL(link.href, window.location.href);
      if (destination.origin === window.location.origin &&
        destination.pathname !== window.location.pathname &&
        !window.confirm(message)
      ) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    };
    window.addEventListener('beforeunload', warnBeforeLeave);
    document.addEventListener('click', confirmInternalNavigation, true);
    return () => {
      window.removeEventListener('beforeunload', warnBeforeLeave);
      document.removeEventListener('click', confirmInternalNavigation, true);
    };
  }, [hasUnsavedChanges]);

  const refreshSuite = useCallback(async () => {
    const visibleSuite = await loadVisibleSuite(suiteId);
    if (!visibleSuite) {
      setSuite(null);
      setSuiteError('Suite unavailable.');
      return null;
    }
    setSuite(visibleSuite);
    setSuiteError('');
    return visibleSuite;
  }, [suiteId]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setSuite(null);
    setSuiteError('');
    loadVisibleSuite(suiteId)
      .then((visibleSuite) => {
        if (!active) return;
        if (!visibleSuite) {
          setSuiteError('Suite unavailable.');
          return;
        }
        setSuite(visibleSuite);
      })
      .catch(() => {
        if (active) {
          setSuiteError('Unable to load this suite.');
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [suiteId]);

  const loadOptions = useCallback(async () => {
    setOptionsLoading(true);
    setOptionsError('');
    try {
      const [nextStatusSets, nextShapes] = await Promise.all([
        loadPages('/status-sets/query'),
        loadPages('/environment-shapes/query'),
      ]);
      setStatusSets(nextStatusSets);
      setShapes(nextShapes.map((shape) => ({
        ...shape,
        label: `Shape #${shape.id}`,
      })));
    } catch (error) {
      setOptionsError(error.message || 'Unable to load case options.');
    } finally {
      setOptionsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (visibleSuiteId !== undefined) loadOptions();
  }, [loadOptions, visibleSuiteId]);

  const loadProjects = useCallback(async () => {
    setProjectError('');
    setProjects([]);
    try {
      setProjects(await loadPages('/projects/query'));
    } catch (error) {
      setProjectError(error.message || 'Unable to load project details.');
    }
  }, []);

  useEffect(() => {
    if (suiteProjectId !== null && suiteProjectId !== undefined) loadProjects();
  }, [loadProjects, suiteProjectId]);

  const addDraftRow = useCallback(() => {
    const row = emptyDraft(nextRowId.current);
    nextRowId.current += 1;
    setDraftRows((current) => [...current, row]);
  }, []);

  const updateDraftCell = (rowId, key, value) => {
    setDraftRows((current) =>
      current.map((row) => row.id === rowId ? { ...row, [key]: value } : row),
    );
    setRowErrors((current) => {
      const next = { ...current };
      if (next[rowId]) {
        next[rowId] = { ...next[rowId] };
        delete next[rowId][key];
        delete next[rowId].request;
        if (Object.keys(next[rowId]).length === 0) delete next[rowId];
      }
      return next;
    });
  };

  const pasteDraftRange = (event, rowIndex, columnIndex) => {
    const text = event.clipboardData?.getData('text');
    if (!text || (!text.includes('\t') && !text.includes('\n'))) return;
    event.preventDefault();
    const rows = [...draftRows];
    const changed = [];
    parseClipboardTable(text).forEach((cells, rowOffset) => {
      const targetIndex = rowIndex + rowOffset;
      while (rows.length <= targetIndex) {
        rows.push(emptyDraft(nextRowId.current));
        nextRowId.current += 1;
      }
      cells.forEach((value, cellOffset) => {
        const key = CASE_COLUMNS[columnIndex + cellOffset];
        if (key) {
          rows[targetIndex] = { ...rows[targetIndex], [key]: value };
          changed.push({ id: rows[targetIndex].id, key });
        }
      });
    });
    setDraftRows(rows);
    setRowErrors((current) => {
      const next = { ...current };
      changed.forEach(({ id, key }) => {
        if (!next[id]) return;
        next[id] = { ...next[id] };
        delete next[id][key];
        delete next[id].request;
        if (Object.keys(next[id]).length === 0) delete next[id];
      });
      return next;
    });
  };

  const saveDraftRows = async () => {
    if (
      saving ||
      optionsLoading ||
      optionsError ||
      detailedEditor?.mode === 'draft'
    ) return;
    setSaveError('');
    setSaveProgress('');
    const categoriesByName = new Map(
      suite.categories.map((category) => [
        category.name.trim().toLocaleLowerCase(),
        category,
      ]),
    );
    const statusSetsByName = new Map(
      statusSets.map((statusSet) => [
        statusSet.name.trim().toLocaleLowerCase(),
        statusSet,
      ]),
    );
    const shapesByName = new Map(
      shapes.map((shape) => [shape.label.toLocaleLowerCase(), shape]),
    );
    const errors = {};
    const resolved = draftRows.map((row) => {
      const rowError = {};
      if (!row.name.trim()) rowError.name = 'Required';
      const category = categoriesByName.get(row.category.trim().toLocaleLowerCase());
      if (!category) rowError.category = row.category.trim()
        ? 'Category does not exist in this suite'
        : 'Required';
      const statusSet = statusSetsByName.get(row.statusSet.trim().toLocaleLowerCase());
      if (!statusSet) rowError.statusSet = row.statusSet.trim()
        ? 'Status set does not exist'
        : 'Required';
      const shape = row.shape.trim()
        ? shapesByName.get(row.shape.trim().toLocaleLowerCase())
        : null;
      if (row.shape.trim() && !shape) rowError.shape = 'Environment shape does not exist';
      if (Object.keys(rowError).length) errors[row.id] = rowError;
      return { row, category, statusSet, shape };
    });
    setRowErrors(errors);
    const validRows = resolved.filter(({ row }) => !errors[row.id]);
    if (validRows.length === 0) return;

    setSaving(true);
    const savedRowIds = new Set();
    const batchCount = Math.ceil(validRows.length / CREATE_BATCH_SIZE);
    try {
      for (let offset = 0; offset < validRows.length; offset += CREATE_BATCH_SIZE) {
        const batch = validRows.slice(offset, offset + CREATE_BATCH_SIZE);
        const batchNumber = Math.floor(offset / CREATE_BATCH_SIZE) + 1;
        setSaveProgress(`Saving batch ${batchNumber} of ${batchCount}...`);
        try {
          const createdCases = await api.post(
            '/test-cases',
            batch.map(({ row, category, statusSet, shape }) =>
              caseCreatePayload(row, category, statusSet, shape),
            ),
          );
          if (
            !Array.isArray(createdCases) ||
            createdCases.length !== batch.length ||
            createdCases.some((testCase) => !testCase?.id)
          ) {
            throw new Error('The API did not return every created test case.');
          }
          batch.forEach(({ row }, index) => {
            savedRowIds.add(row.id);
            setSuite((current) => current && ({
              ...current,
              test_cases: [...current.test_cases, createdCases[index]],
            }));
          });
        } catch (error) {
          const message = typeof error?.message === 'string'
            ? error.message
            : 'Unable to save this batch.';
          setSaveError(
            `Batch ${batchNumber} failed; later batches were not submitted. ${message}`,
          );
          batch.forEach(({ row }) => {
            errors[row.id] = { ...errors[row.id], request: message };
          });
          break;
        }
      }
      setDraftRows((current) => current.filter((row) => !savedRowIds.has(row.id)));
      setRowErrors(errors);
      if (savedRowIds.size > 0) {
        setSaveProgress(
          `Saved ${savedRowIds.size} case${savedRowIds.size === 1 ? '' : 's'}.`,
        );
      } else {
        setSaveProgress('');
      }
    } finally {
      setSaving(false);
    }
  };

  const startEditing = (testCase) => {
    setEditingCaseId(testCase.id);
    setEditRow(versionToEditRow(testCase));
    setEditError('');
    setDetailedEditor(null);
  };

  const updateEditCell = (key, value) => {
    setEditRow((current) => ({ ...current, [key]: value }));
    setEditError('');
  };

  const openStepsEditor = (mode, id, text) => {
    const parsed = parseStepsText(text || '');
    setDetailedEditor({ mode, id });
    setDetailedSteps(parsed.steps);
    setMarkerStyles(parsed.markerStyles);
  };

  const cancelStepsEditor = () => {
    setDetailedEditor(null);
  };

  const saveStepsEditor = () => {
    if (detailedEditor?.mode === 'draft') {
      const current = draftRows.find((row) => row.id === detailedEditor.id);
      if (current) {
        updateDraftCell(
          current.id,
          'steps',
          serializeSteps(detailedSteps, markerStyles),
        );
      }
    } else if (detailedEditor?.mode === 'edit') {
      updateEditCell('steps', serializeSteps(detailedSteps, markerStyles));
    }
    setDetailedEditor(null);
  };

  const saveEdit = async (testCase) => {
    if (!editRow || editSaving || detailedEditor?.mode === 'edit') return;
    const statusSet = statusSets.find(
      (item) => String(item.id) === editRow.statusSet,
    );
    const shape = shapes.find((item) => String(item.id) === editRow.shape);
    if (!editRow.name.trim() || !statusSet) {
      setEditError(!editRow.name.trim() ? 'Enter a test-case name.' : 'Select a status set.');
      return;
    }
    if (editRow.shape && !shape) {
      setEditError('Select a valid environment shape.');
      return;
    }

    setEditSaving(true);
    setEditError('');
    try {
      await api.post(`/test-cases/${testCase.id}/versions`, {
        parent_version_id: testCase.tip_version.id,
        status_set_id: statusSet.id,
        environment_shape_id: shape?.id ?? null,
        name: editRow.name.trim(),
        description: editRow.description.trim() || null,
        steps: editRow.steps.trim() || null,
        expected_result: editRow.expectedResult.trim() || null,
      });
      setEditingCaseId(null);
      setEditRow(null);
      setSaveProgress('Saved changes.');
      try {
        await refreshSuite();
      } catch {
        setSuiteError('Changes were saved, but the suite could not be refreshed.');
      }
    } catch (error) {
      setEditError(error.message || 'Unable to save changes.');
    } finally {
      setEditSaving(false);
    }
  };

  const handleCategoriesCreated = (created) => {
    setSuite((current) => {
      if (!current) return current;
      const existingIds = new Set(current.categories.map((category) => category.id));
      return {
        ...current,
        categories: [
          ...current.categories,
          ...created.filter((category) => !existingIds.has(category.id)),
        ],
      };
    });
    const createdNames = new Set(
      created.map((category) => category.name.trim().toLocaleLowerCase()),
    );
    setRowErrors((current) => {
      const next = { ...current };
      draftRows.forEach((row) => {
        if (
          !createdNames.has(row.category.trim().toLocaleLowerCase()) ||
          !next[row.id]?.category
        ) return;
        const remainingErrors = { ...next[row.id] };
        delete remainingErrors.category;
        if (Object.keys(remainingErrors).length === 0) {
          delete next[row.id];
        } else {
          next[row.id] = remainingErrors;
        }
      });
      return next;
    });
  };

  const casesByCategory = new Map();
  suite?.test_cases.forEach((testCase) => {
    const cases = casesByCategory.get(testCase.category_id) || [];
    cases.push(testCase);
    casesByCategory.set(testCase.category_id, cases);
  });
  const projectName = projects.find((project) => project.id === suite?.project_id)?.name;
  const existingCategoryNames = new Set(
    (suite?.categories || []).map((category) => category.name.trim().toLocaleLowerCase()),
  );
  const seenMissingCategoryNames = new Set();
  const missingCategoryNames = draftRows
    .map((row) => row.category.trim())
    .filter((name) => {
      const normalizedName = name.toLocaleLowerCase();
      if (!name || existingCategoryNames.has(normalizedName) || seenMissingCategoryNames.has(normalizedName)) {
        return false;
      }
      seenMissingCategoryNames.add(normalizedName);
      return true;
    });
  const comboOptions = {
    category: (suite?.categories || []).map((category) => ({
      value: String(category.id),
      label: category.name,
    })),
    statusSet: statusSets.map((statusSet) => ({
      value: String(statusSet.id),
      label: statusSet.name,
    })),
    shape: shapes.map((shape) => ({
      value: String(shape.id),
      label: shape.label,
    })),
  };

  const returnToCatalog = () => {
    if (
      hasUnsavedChanges &&
      !window.confirm('Leave this suite? Unsaved test case changes will be lost.')
    ) return;
    navigate('/test-catalog');
  };

  if (loading) {
    return <main className="catalog-page"><p className="catalog-message">Loading suite...</p></main>;
  }
  if (suiteError || !suite) {
    return (
      <main className="catalog-page">
        <button className="project-form-back" type="button" onClick={returnToCatalog}>
          <VscArrowLeft aria-hidden="true" /> BACK TO TEST CATALOG
        </button>
        <div className="catalog-error" role="alert">
          <p>{suiteError || 'Suite unavailable.'}</p>
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={() => {
              setLoading(true);
              refreshSuite()
                .catch(() => setSuiteError('Unable to load this suite.'))
                .finally(() => setLoading(false));
            }}
          >
            RETRY
          </button>
        </div>
      </main>
    );
  }

  return (
    <main className="catalog-page suite-workspace-page">
      <button
        className="project-form-back"
        type="button"
        disabled={saving || editSaving}
        onClick={returnToCatalog}
      >
        <VscArrowLeft aria-hidden="true" /> BACK TO TEST CATALOG
      </button>
      <header className="catalog-page-heading suite-workspace-heading">
        <p className="eyebrow">TEST CATALOG / TEST SUITE</p>
        <div className="catalog-heading-row">
          <div>
            <h1>{suite.name}</h1>
            <p>
              {suite.project_id ? projectName || `Project #${suite.project_id}` : 'Shared suite'}
              {' · '}{suite.categories.length} categories
              {' · '}{suite.test_cases.length} test cases
            </p>
          </div>
          <div className="suite-workspace-toolbar">
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => {
                setCategoryDialogInitialNames([]);
                setShowCategoryDialog(true);
              }}
            >
              <VscAdd aria-hidden="true" /> CATEGORIES
            </button>
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => setResourceKind('status-set')}
            >
              <VscAdd aria-hidden="true" /> STATUS SET
            </button>
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => setResourceKind('environment-shape')}
            >
              <VscAdd aria-hidden="true" /> ENVIRONMENT SHAPE
            </button>
          </div>
        </div>
      </header>

      {optionsError && (
        <div className="catalog-error" role="alert">
          <p>{optionsError}</p>
          <button className="technical-button technical-button-secondary" type="button" onClick={loadOptions}>
            RETRY OPTIONS
          </button>
        </div>
      )}
      {projectError && suite.project_id && (
        <div className="catalog-error" role="alert">
          <p>{projectError} Showing the project identifier instead.</p>
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={loadProjects}
          >
            RETRY PROJECT DETAILS
          </button>
        </div>
      )}
      {saveError && <p className="project-form-status error-message" role="alert">{saveError}</p>}
      {saveProgress && <p className="suite-workspace-status" role="status">{saveProgress}</p>}
      {suiteError && (
        <div className="catalog-error" role="alert">
          <p>{suiteError}</p>
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={() => {
              setLoading(true);
              refreshSuite()
                .catch(() => setSuiteError('Unable to load this suite.'))
                .finally(() => setLoading(false));
            }}
          >
            RETRY SUITE
          </button>
        </div>
      )}

      <div className="suite-workspace-table-wrap">
        <table className="suite-workspace-table">
          <thead>
            <tr>
              {[...CASE_COLUMNS.map((column) => CASE_COLUMN_LABELS[column]), ''].map((label, index) => (
                <th scope="col" key={`${label}-${index}`}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {suite.categories.flatMap((category) => {
              const cases = casesByCategory.get(category.id) || [];
              if (!cases.length) {
                return (
                  <tr className="suite-workspace-existing" key={`empty-${category.id}`}>
                    <td />
                    <td>{category.name}</td>
                    <td className="suite-workspace-empty" colSpan={CASE_COLUMNS.length - 2}>No test cases yet</td>
                    <td />
                  </tr>
                );
              }
              return cases.map((testCase) => {
                const version = testCase.tip_version;
                const editing = editingCaseId === testCase.id;
                const expanded = expandedCases.has(testCase.id);
                return (
                  <Fragment key={testCase.id}>
                    <tr className={editing ? 'suite-workspace-editing' : 'suite-workspace-existing'}>
                      {editing ? (
                        <>
                          {CASE_COLUMNS.map((key) => (
                            <td key={key}>
                              {key === 'category' ? (
                                <span>{category.name}</span>
                              ) : key === 'statusSet' ? (
                                <select
                                  aria-label={`${CASE_COLUMN_LABELS[key]} for ${version.name}`}
                                  disabled={optionsLoading || editSaving}
                                  value={editRow.statusSet}
                                  onChange={(event) => updateEditCell(key, event.target.value)}
                                >
                                  <option value="">Select status set</option>
                                  {statusSets.map((item) => (
                                    <option key={item.id} value={item.id}>{item.name}</option>
                                  ))}
                                </select>
                              ) : key === 'shape' ? (
                                <select
                                  aria-label={`${CASE_COLUMN_LABELS[key]} for ${version.name}`}
                                  disabled={optionsLoading || editSaving}
                                  value={editRow.shape}
                                  onChange={(event) => updateEditCell(key, event.target.value)}
                                >
                                  <option value="">None</option>
                                  {shapes.map((item) => (
                                    <option key={item.id} value={item.id}>{item.label}</option>
                                  ))}
                                </select>
                              ) : (
                                <>
                                  <textarea
                                    aria-label={`${CASE_COLUMN_LABELS[key]} for ${version.name}`}
                                    rows={2}
                                    disabled={editSaving}
                                    value={editRow[key]}
                                    onChange={(event) => updateEditCell(key, event.target.value)}
                                  />
                                  {key === 'steps' && (
                                    <button
                                      className="suite-workspace-inline-action"
                                      type="button"
                                      disabled={editSaving}
                                      onClick={() => openStepsEditor('edit', testCase.id, editRow.steps)}
                                    >
                                      EDIT STEPS
                                    </button>
                                  )}
                                </>
                              )}
                            </td>
                          ))}
                          <td className="suite-workspace-actions">
                            <button
                              className="suite-workspace-icon-button"
                              type="button"
                              title="Save changes"
                              aria-label="Save changes"
                              disabled={editSaving || optionsLoading || Boolean(optionsError) || detailedEditor?.mode === 'edit'}
                              onClick={() => saveEdit(testCase)}
                            >
                              <VscSave aria-hidden="true" />
                            </button>
                            <button
                              className="suite-workspace-icon-button"
                              type="button"
                              title="Cancel editing"
                              aria-label="Cancel editing"
                              disabled={editSaving}
                              onClick={() => {
                                setEditingCaseId(null);
                                setEditRow(null);
                                setEditError('');
                                setDetailedEditor(null);
                              }}
                            >
                              <VscClose aria-hidden="true" />
                            </button>
                          </td>
                        </>
                      ) : (
                        <>
                          <td>{version.name}</td>
                          <td>{category.name}</td>
                          <td>{version.description || '—'}</td>
                          <td>{version.steps || '—'}</td>
                          <td>{version.expected_result || '—'}</td>
                          <td>{testCase.status_set_name}</td>
                          <td>{version.environment_shape_id ? `Shape #${version.environment_shape_id}` : '—'}</td>
                          <td className="suite-workspace-actions">
                            <button
                              className="suite-workspace-icon-button"
                              type="button"
                              aria-label={`${expanded ? 'Hide' : 'Show'} details for ${version.name}`}
                              aria-expanded={expanded}
                              onClick={() => setExpandedCases((current) => {
                                const next = new Set(current);
                                if (next.has(testCase.id)) next.delete(testCase.id);
                                else next.add(testCase.id);
                                return next;
                              })}
                            >
                              <VscInfo aria-hidden="true" />
                            </button>
                            <button
                              className="suite-workspace-icon-button"
                              type="button"
                              aria-label={`Edit ${version.name}`}
                              disabled={editSaving || Boolean(editingCaseId)}
                              onClick={() => startEditing(testCase)}
                            >
                              <VscEdit aria-hidden="true" />
                            </button>
                          </td>
                        </>
                      )}
                    </tr>
                    {editing && editError && (
                      <tr>
                        <td className="suite-workspace-row-error" colSpan={CASE_COLUMNS.length + 1}>
                          {editError}
                        </td>
                      </tr>
                    )}
                    {!editing && expanded && (
                      <tr>
                        <td className="suite-workspace-row-details" colSpan={CASE_COLUMNS.length + 1}>
                          <strong>{version.name}</strong>
                          <p>{version.description || 'No description provided.'}</p>
                          <p><strong>Steps</strong>{'\n'}{version.steps || 'Not provided'}</p>
                          <p><strong>Expected result</strong>{'\n'}{version.expected_result || 'Not provided'}</p>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              });
            })}
            {draftRows.map((row, rowIndex) => (
              <Fragment key={`draft-${row.id}`}>
                <tr className="suite-workspace-draft">
                  {CASE_COLUMNS.map((key, columnIndex) => (
                    <td key={key}>
                      {['category', 'statusSet', 'shape'].includes(key) ? (
                        <SuiteComboBox
                          label={`${CASE_COLUMN_LABELS[key]}, new case row ${rowIndex + 1}`}
                          value={row[key]}
                          options={comboOptions[key]}
                          invalid={Boolean(rowErrors[row.id]?.[key])}
                          disabled={saving || optionsLoading}
                          onChange={(value) => updateDraftCell(row.id, key, value)}
                          onPaste={(event) => pasteDraftRange(event, rowIndex, columnIndex)}
                        />
                      ) : ['description', 'steps', 'expectedResult'].includes(key) ? (
                        <textarea
                          aria-label={`${CASE_COLUMN_LABELS[key]}, new case row ${rowIndex + 1}`}
                          rows={2}
                          aria-invalid={Boolean(rowErrors[row.id]?.[key])}
                          value={row[key]}
                          disabled={saving || optionsLoading}
                          onChange={(event) => updateDraftCell(row.id, key, event.target.value)}
                          onPaste={(event) => pasteDraftRange(event, rowIndex, columnIndex)}
                        />
                      ) : (
                        <input
                          aria-label={`${CASE_COLUMN_LABELS[key]}, new case row ${rowIndex + 1}`}
                          aria-invalid={Boolean(rowErrors[row.id]?.[key])}
                          value={row[key]}
                          disabled={saving || optionsLoading}
                          onChange={(event) => updateDraftCell(row.id, key, event.target.value)}
                          onPaste={(event) => pasteDraftRange(event, rowIndex, columnIndex)}
                        />
                      )}
                      {key === 'steps' && (
                        <button
                          className="suite-workspace-inline-action"
                          type="button"
                          disabled={saving}
                          onClick={() => openStepsEditor('draft', row.id, row.steps)}
                        >
                          EDIT STEPS
                        </button>
                      )}
                      {rowErrors[row.id]?.[key] && (
                        <small className="suite-workspace-cell-error">{rowErrors[row.id][key]}</small>
                      )}
                      {columnIndex === 0 && rowErrors[row.id]?.request && (
                        <small className="suite-workspace-cell-error">{rowErrors[row.id].request}</small>
                      )}
                    </td>
                  ))}
                  <td className="suite-workspace-actions">
                    <button
                      className="suite-workspace-icon-button"
                      type="button"
                      aria-label={`Remove new case row ${rowIndex + 1}`}
                      disabled={saving}
                      onClick={() => {
                        setDraftRows((current) => current.filter((item) => item.id !== row.id));
                        if (detailedEditor?.mode === 'draft' && detailedEditor.id === row.id) {
                          setDetailedEditor(null);
                        }
                        setRowErrors((current) => {
                          const next = { ...current };
                          delete next[row.id];
                          return next;
                        });
                      }}
                    >
                      <VscClose aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              </Fragment>
            ))}
            <tr className="suite-workspace-add-row">
              <td colSpan={CASE_COLUMNS.length + 1}>
                <button
                  className="catalog-add-case-button"
                  type="button"
                  disabled={saving || editSaving || Boolean(editingCaseId)}
                  onClick={addDraftRow}
                >
                  Add test cases <VscAdd aria-hidden="true" />
                </button>
                {draftRows.length > 0 && (
                  <div className="suite-workspace-draft-actions">
                    <span>{draftRows.length} unsaved row{draftRows.length === 1 ? '' : 's'}</span>
                    {missingCategoryNames.length > 0 && (
                      <button
                        className="technical-button technical-button-secondary"
                        type="button"
                        onClick={() => {
                          setCategoryDialogInitialNames(missingCategoryNames);
                          setShowCategoryDialog(true);
                        }}
                      >
                        {missingCategoryNames.length} {missingCategoryNames.length === 1
                          ? "CATEGORY DOESN'T EXIST"
                          : "CATEGORIES DON'T EXIST"} - REVIEW
                      </button>
                    )}
                    <button
                      className="technical-button technical-button-secondary"
                      type="button"
                      disabled={saving}
                      onClick={() => {
                        setDraftRows([]);
                        setRowErrors({});
                        setDetailedEditor(null);
                        setSaveError('');
                        setSaveProgress('');
                      }}
                    >
                      DISCARD DRAFTS
                    </button>
                    <button
                      className="technical-button"
                      type="button"
                      disabled={
                        saving ||
                        optionsLoading ||
                        Boolean(optionsError) ||
                        detailedEditor?.mode === 'draft'
                      }
                      onClick={saveDraftRows}
                    >
                      {saving ? 'SAVING...' : 'SAVE TEST CASES'}
                    </button>
                  </div>
                )}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      {detailedEditor && (
        <div className="catalog-dialog-backdrop suite-steps-backdrop">
          <section
            className="catalog-dialog suite-steps-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="suite-steps-dialog-title"
          >
            <header className="catalog-dialog-header">
              <div>
                <p className="eyebrow">TEST CASE / STEPS</p>
                <h2 id="suite-steps-dialog-title">Edit test steps</h2>
                <p>Cancel discards changes made in this editor.</p>
              </div>
              <button
                className="catalog-dialog-close"
                type="button"
                aria-label="Discard step edits and close"
                onClick={cancelStepsEditor}
              >
                <VscClose aria-hidden="true" />
              </button>
            </header>
            <StepListEditor
              steps={detailedSteps}
              setSteps={setDetailedSteps}
              markerStyles={markerStyles}
              setMarkerStyles={setMarkerStyles}
            />
            <footer className="case-dialog-actions suite-steps-actions">
              <button
                className="technical-button technical-button-secondary"
                type="button"
                onClick={cancelStepsEditor}
              >
                CANCEL
              </button>
              <button className="technical-button" type="button" onClick={saveStepsEditor}>
                SAVE STEPS
              </button>
            </footer>
          </section>
        </div>
      )}

      {resourceKind && (
        <CatalogResourceDialog
          kind={resourceKind}
          onClose={() => setResourceKind('')}
          onCreated={() => {
            setResourceKind('');
            loadOptions();
          }}
        />
      )}
      {showCategoryDialog && (
        <CategoryBulkDialog
          suite={suite}
          categories={suite.categories}
          initialNames={categoryDialogInitialNames}
          onClose={() => setShowCategoryDialog(false)}
          onCreated={handleCategoriesCreated}
        />
      )}
    </main>
  );
}

export default TestSuiteWorkspacePage;
