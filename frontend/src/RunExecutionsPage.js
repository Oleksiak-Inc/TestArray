import {
  Fragment,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from './api/client';
import { useClickOutside } from './useClickOutside';
import {
  VscChevronDown,
  VscChevronRight,
  VscClearAll,
  VscClose,
  VscDebugContinue,
  VscDebugPause,
  VscDebugStart,
  VscGear,
  VscAccount,
  VscCheck,
  VscChevronLeft,
  VscLayoutSidebarRight,
  VscLayoutSidebarRightOff,
  VscHistory,
  VscInfo,
  VscSave,
  VscDeviceCamera,
} from 'react-icons/vsc';
import html2canvas from 'html2canvas';

const UNASSIGNED = 'unassigned';
const ENVIRONMENT_FIELDS_STORAGE_KEY =
  'testarray.runExecutionHiddenEnvironmentFieldsByShape';
const LEGACY_ENVIRONMENT_FIELDS_STORAGE_KEY =
  'testarray.runExecutionHiddenEnvironmentFields';

function readHiddenEnvironmentFields() {
  try {
    const storedByShape = window.localStorage.getItem(
      ENVIRONMENT_FIELDS_STORAGE_KEY,
    );
    if (storedByShape) {
      const parsedByShape = JSON.parse(storedByShape);
      if (parsedByShape && typeof parsedByShape === 'object' && !Array.isArray(parsedByShape)) {
        return Object.fromEntries(
          Object.entries(parsedByShape).map(([shapeKey, fields]) => [
            shapeKey,
            Array.isArray(fields)
              ? fields.filter((field) => typeof field === 'string')
              : [],
          ]),
        );
      }
    }

    const legacyStored = window.localStorage.getItem(
      LEGACY_ENVIRONMENT_FIELDS_STORAGE_KEY,
    );
    const legacyFields = legacyStored ? JSON.parse(legacyStored) : [];
    return Array.isArray(legacyFields)
      ? { '*': legacyFields.filter((field) => typeof field === 'string') }
      : {};
  } catch {
    return {};
  }
}

function stableValue(value) {
  if (Array.isArray(value)) {
    return value.map(stableValue);
  }
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .map((key) => [key, stableValue(value[key])]),
    );
  }
  return value;
}

function environmentShapeKey(version) {
  return version?.environment_shape_id === null ||
    version?.environment_shape_id === undefined
    ? 'none'
    : String(version.environment_shape_id);
}

function environmentKey(execution) {
  return JSON.stringify([
    environmentShapeKey(execution.test_case_version),
    stableValue(execution.environment),
  ]);
}

function hiddenFieldsForShape(hiddenFieldsByShape, shapeKey) {
  return hiddenFieldsByShape[shapeKey] || hiddenFieldsByShape['*'] || [];
}

function environmentLabel(environment, hiddenFields) {
  if (!environment || Object.keys(environment).length === 0) {
    return 'NO ENVIRONMENT';
  }
  const visibleFields = Object.entries(environment).filter(
    ([name]) => !hiddenFields.has(name),
  );
  if (visibleFields.length === 0) {
    return 'NO VISIBLE ENVIRONMENT FIELDS';
  }
  return visibleFields
    .map(([name, value]) => `${name}: ${formatEnvironmentValue(value)}`)
    .join(' · ');
}

function environmentSearchMatches(environment, expression) {
  if (!expression) {
    return true;
  }
  const values = environment || {};
  const searchableEnvironment = Object.keys(values)
    .sort()
    .map((key) => values[key])
    .map((value) =>
      typeof value === 'string' ? value : JSON.stringify(value),
    )
    .join(' ');
  return expression.test(searchableEnvironment);
}

function executionSuiteName(execution) {
  return (
    execution.test_suite_name ||
    execution.test_case_version?.test_suite_name ||
    'UNKNOWN SUITE'
  );
}

function executionCategoryName(execution) {
  return execution.test_case_version?.category_name || 'UNKNOWN CATEGORY';
}

function executionCaseName(execution) {
  return (
    execution.test_case_version?.name ||
    `TEST CASE VERSION ${execution.test_case_version_id}`
  );
}

function executionAssigneeValue(execution) {
  return execution.assigned_to === null
    ? UNASSIGNED
    : String(execution.assigned_to);
}

function makeFilterOptions(
  values,
  selectedValues,
  labels = new Map(),
  unavailableLabel,
) {
  const optionValues = new Set(values);
  selectedValues?.forEach((value) => optionValues.add(value));
  return [...optionValues]
    .map((value) => ({
      value,
      label: labels.get(value) || unavailableLabel || value,
    }))
    .sort((left, right) =>
      left.label.localeCompare(right.label, undefined, {
        sensitivity: 'base',
      }),
    );
}

function compileRegex(value) {
  if (!value.trim()) {
    return { expression: null, error: '' };
  }
  try {
    return { expression: new RegExp(value, 'i'), error: '' };
  } catch {
    return { expression: null, error: 'Enter a valid regular expression.' };
  }
}

function ExecutionSlicer({
  label,
  options,
  selectedValues,
  onChange,
  search,
  onSearchChange,
  searchResult,
  matches = (option, expression) => expression.test(option.label),
}) {
  const visibleOptions = searchResult.error
    ? []
    : options.filter(
        (option) =>
          !searchResult.expression ||
          matches(option, searchResult.expression),
      );
  const allSelected =
    selectedValues === null ||
    (options.length > 0 &&
      options.every((option) => selectedValues.includes(option.value)));

  const toggleOption = (value) => {
    const selected = new Set(
      selectedValues === null
        ? options.map((option) => option.value)
        : selectedValues,
    );
    if (selected.has(value)) {
      selected.delete(value);
    } else {
      selected.add(value);
    }
    onChange([...selected]);
  };

  return (
    <section className="run-execution-slicer" aria-label={`${label} slicer`}>
      <label className="run-execution-slicer-search">
        <span>{label}</span>
        <input
          type="search"
          value={search}
          aria-invalid={Boolean(searchResult.error)}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder={`Regex search ${label.toLocaleLowerCase()}...`}
        />
      </label>
      {searchResult.error && (
        <p className="run-execution-slicer-error" role="alert">
          {searchResult.error}
        </p>
      )}
      <label className="run-execution-slicer-option run-execution-slicer-all">
        <input
          type="checkbox"
          checked={allSelected}
          onChange={() => onChange(allSelected ? [] : null)}
        />
        <span>ALL {label}</span>
      </label>
      <div className="run-execution-slicer-options">
        {visibleOptions.map((option) => (
          <label
            className={`run-execution-slicer-option${option.available === false ? ' is-unavailable' : ''}`}
            key={option.value}
            title={option.label}
          >
            <input
              type="checkbox"
              checked={
                selectedValues === null ||
                selectedValues.includes(option.value)
              }
              onChange={() => toggleOption(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
        {visibleOptions.length === 0 && !searchResult.error && (
          <p className="run-execution-slicer-empty">NO MATCHING ITEMS</p>
        )}
      </div>
    </section>
  );
}

function ExecutionRegexFilter({ label, value, onChange, result }) {
  return (
    <label className="run-execution-slicer-search">
      <span>{label}</span>
      <input
        type="search"
        value={value}
        aria-invalid={Boolean(result.error)}
        onChange={(event) => onChange(event.target.value)}
        placeholder={`Regex search ${label.toLocaleLowerCase()}...`}
      />
      {result.error && (
        <small className="run-execution-slicer-error" role="alert">
          {result.error}
        </small>
      )}
    </label>
  );
}

function formatEnvironmentValue(value) {
  if (value === null) {
    return 'NULL';
  }
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

function assigneeLabel(execution) {
  if (execution.assigned_to === null) {
    return 'UNASSIGNED';
  }
  const name = [
    execution.assigned_to_first_name,
    execution.assigned_to_last_name,
  ]
    .filter(Boolean)
    .join(' ');
  return name || execution.assigned_to_email || `USER ${execution.assigned_to}`;
}

function formatExecutionDuration(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) {
    return 'UNAVAILABLE';
  }
  const totalSeconds = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const remainingSeconds = totalSeconds % 60;
  return [hours, minutes, remainingSeconds]
    .map((value) => String(value).padStart(2, '0'))
    .join(':');
}

function ExecutionStatusDistribution({ aggregate, label }) {
  return (
    <div className="run-category-status-groups">
      {aggregate.status_sets.map((statusSet) => {
        const total = statusSet.statuses.reduce(
          (sum, status) => sum + status.execution_count,
          0,
        );
        if (statusSet.statuses.length === 0) {
          return null;
        }
        const leadingStatus = [...statusSet.statuses].sort(
          (left, right) => right.execution_count - left.execution_count,
        )[0];
        const leadingPercentage =
          total > 0
            ? Math.round((leadingStatus.execution_count / total) * 100)
            : 0;
        const distributionLabel = statusSet.statuses
          .map(
            (status) =>
              `${status.status_name}: ${
                total > 0
                  ? Math.round((status.execution_count / total) * 100)
                  : 0
              }%`,
          )
          .join(", ");
        const tooltip = `Status set ${statusSet.status_set_id}. ${distributionLabel}`;

        return (
          <div
            className="run-category-status-group"
            key={statusSet.status_set_id}
          >
            <div
              className="run-category-status-distribution"
              role="img"
              aria-label={`Status distribution for ${label}, set ${statusSet.status_set_id}: ${distributionLabel}`}
              title={tooltip}
            >
              {statusSet.statuses.map((status) => (
                <span
                  key={status.status_id ?? "unclassified"}
                  title={`${status.status_name}: ${status.execution_count} (${total > 0 ? Math.round((status.execution_count / total) * 100) : 0}%)`}
                  style={{
                    width: `${total > 0 ? (status.execution_count / total) * 100 : 0}%`,
                    backgroundColor: status.background_color || "#c8cdd1",
                  }}
                />
              ))}
              <strong className="run-category-status-leading">
                {leadingStatus.status_name} · {leadingPercentage}%
              </strong>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function ExecutionDetailsDialog({
  run,
  execution,
  currentUser,
  onClose,
  onExecutionUpdated,
}) {
  const [details, setDetails] = useState(execution);
  const [attachments, setAttachments] = useState([]);
  const [pendingAttachments, setPendingAttachments] = useState([]);
  const [projectMembers, setProjectMembers] = useState([]);
  const [assignedTo, setAssignedTo] = useState(
    execution.assigned_to === null ? '' : String(execution.assigned_to),
  );
  const [statusId, setStatusId] = useState(
    execution.status_id === null ? '' : String(execution.status_id),
  );
  const [actualResult, setActualResult] = useState(execution.actual_result || '');
  const [transitionState, setTransitionState] = useState(
    execution.running ? 'Paused' : 'In progress',
  );
  const [environmentDraft, setEnvironmentDraft] = useState(
    execution.environment || {},
  );
  const [dirtyEnvironmentFields, setDirtyEnvironmentFields] = useState(
    new Set(),
  );
  const [loading, setLoading] = useState(true);
  const [detailsLoaded, setDetailsLoaded] = useState(false);
  const [detailsRetryKey, setDetailsRetryKey] = useState(0);
  const [loadingProjectMembers, setLoadingProjectMembers] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [projectMembersError, setProjectMembersError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');
  const [executionSaved, setExecutionSaved] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [completeConfirmationOpen, setCompleteConfirmationOpen] =
    useState(false);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const dialogRef = useRef(null);
  const completionDialogRef = useRef(null);
  const completionReturnFocusRef = useRef(null);
  const historyRequestIdRef = useRef(0);
  const dialogContentRef = useRef(null);
  const dialogFooterRef = useRef(null);
  const attachmentIdRef = useRef(0);

  useEffect(() => {
    const content = dialogContentRef.current;
    const footer = dialogFooterRef.current;
    if (!footer) {
      return undefined;
    }

    const updateFooterProgress = () => {
      const progress =
        content &&
        content.scrollHeight > content.clientHeight &&
        content.scrollHeight - content.clientHeight - content.scrollTop <= 2
          ? 1
          : 0;
      footer.style.setProperty('--footer-progress', String(progress));
      footer.style.setProperty('--footer-icon-opacity', String(1 - progress));
      footer.style.setProperty(
        '--footer-icon-width',
        `${16 * (1 - progress)}px`,
      );
      footer.style.setProperty('--footer-label-width', `${160 * progress}px`);
      footer.style.setProperty(
        '--footer-button-height',
        `${28 + 12 * progress}px`,
      );
      footer.style.setProperty(
        '--footer-button-gap',
        `${3 + 5 * progress}px`,
      );
      footer.style.setProperty(
        '--footer-button-padding',
        `${6 + 10 * progress}px`,
      );
      footer.style.setProperty('--footer-font-size', `${9 + 3 * progress}px`);
    };

    updateFooterProgress();
    content?.addEventListener('scroll', updateFooterProgress, {
      passive: true,
    });
    return () => {
      content?.removeEventListener('scroll', updateFooterProgress);
    };
  }, [loading]);

  useEffect(() => {
    if (!executionSaved) {
      return undefined;
    }

    const timeoutId = window.setTimeout(() => setExecutionSaved(false), 10000);
    return () => window.clearTimeout(timeoutId);
  }, [executionSaved]);

  useEffect(() => {
    dialogRef.current?.focus();
    let active = true;
    setLoading(true);
    setDetailsLoaded(false);
    setError('');
    setLoadingProjectMembers(true);
    setProjectMembersError('');
    api
      .post('/executions/get', { execution_id: execution.id })
      .then((responses) => {
        if (!active) {
          return;
        }
        if (!Array.isArray(responses) || responses.length === 0) {
          throw new Error('Execution details are unavailable.');
        }
        const loadedDetails = responses[0];
        setDetailsLoaded(true);
        setDetails(loadedDetails);
        setAttachments(loadedDetails.attachments || []);
        setTransitionState(loadedDetails.running ? 'Paused' : 'In progress');
        setAssignedTo(
          loadedDetails.assigned_to === null
            ? ''
            : String(loadedDetails.assigned_to),
        );
        setStatusId(
          loadedDetails.status_id === null
            ? ''
            : String(loadedDetails.status_id),
        );
        setActualResult(loadedDetails.actual_result || '');
        setEnvironmentDraft(loadedDetails.environment || {});
      })
      .catch((requestError) => {
        if (active) {
          setDetailsLoaded(false);
          setError(requestError.message || 'Unable to load execution details.');
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    api
      .post('/project-memberships/query', {
        queries: [{ project_id: [run.project_id] }],
        offset: 0,
        limit: 500,
      })
      .then((memberships) => {
        if (active) {
          const membersById = new Map();
          memberships.forEach((membership) => {
            membersById.set(membership.user_id, {
              id: membership.user_id,
              first_name: membership.user_first_name,
              last_name: membership.user_last_name,
              email: membership.user_email,
            });
          });
          setProjectMembers([...membersById.values()]);
        }
      })
      .catch((requestError) => {
        if (active) {
          setProjectMembersError(
            requestError.message || 'Unable to load project members.',
          );
        }
      })
      .finally(() => {
        if (active) {
          setLoadingProjectMembers(false);
        }
      });

    return () => {
      active = false;
    };
  }, [execution.id, run.project_id, detailsRetryKey]);

  useEffect(() => {
    const backdrop = dialogRef.current?.closest(
      '.execution-dialog-backdrop',
    );
    const backgroundElements = [];
    let currentElement = backdrop;
    while (
      currentElement?.parentElement &&
      currentElement.parentElement !== document.body
    ) {
      const parent = currentElement.parentElement;
      for (const element of Array.from(parent.children)) {
        if (
          element !== currentElement &&
          !backgroundElements.includes(element)
        ) {
          backgroundElements.push(element);
        }
      }
      currentElement = parent;
    }
    const previousInertValues = backgroundElements.map(
      (element) => element.inert,
    );
    backgroundElements.forEach((element) => {
      element.inert = true;
    });

    return () => {
      backgroundElements.forEach((element, index) => {
        element.inert = previousInertValues[index];
      });
    };
  }, []);

  useEffect(() => {
    if (!completeConfirmationOpen) {
      return undefined;
    }

    const dialog = dialogRef.current;
    const confirmation = completionDialogRef.current?.closest(
      '.execution-complete-confirmation',
    );
    const backgroundElements = Array.from(dialog?.children || []).filter(
      (element) => element !== confirmation,
    );
    const previousInertValues = backgroundElements.map(
      (element) => element.inert,
    );
    completionReturnFocusRef.current = document.activeElement;
    backgroundElements.forEach((element) => {
      element.inert = true;
    });
    completionDialogRef.current
      ?.querySelector('button:not(:disabled)')
      ?.focus();

    return () => {
      backgroundElements.forEach((element, index) => {
        element.inert = previousInertValues[index];
      });
      if (completionReturnFocusRef.current?.isConnected) {
        completionReturnFocusRef.current.focus();
      }
    };
  }, [completeConfirmationOpen]);

  useEffect(
    () => () => {
      historyRequestIdRef.current += 1;
    },
    [],
  );

  const version = details.test_case_version;
  const properties = version?.environment_shape?.properties || {};
  const selectedStatus = (version?.statuses || []).find(
    (status) => status.id === Number(statusId),
  );
  const canEdit =
    Boolean(run.started_at) &&
    !run.done_at &&
    Boolean(details.started_at) &&
    details.running &&
    details.valid &&
    !details.completed_at;
  const canPause =
    Boolean(run.started_at) &&
    !run.done_at &&
    Boolean(details.started_at) &&
    details.running &&
    details.valid &&
    !details.completed_at;
  const canResume =
    Boolean(run.started_at) &&
    !run.done_at &&
    Boolean(details.started_at) &&
    !details.running &&
    details.valid &&
    !details.completed_at;
  const canAssign =
    !run.done_at &&
    !details.started_at &&
    details.valid &&
    !details.completed_at;
  const canComplete =
    Boolean(run.started_at) &&
    !run.done_at &&
    Boolean(details.started_at) &&
    details.valid &&
    !details.completed_at;
  const completionRequirementsMet =
    statusId !== '' && actualResult.trim().length > 0;
  const assignmentChanged =
    assignedTo !==
    (details.assigned_to === null ? '' : String(details.assigned_to));

  const handleSaveAssignment = async () => {
    if (!detailsLoaded) {
      setError('Load execution details successfully before saving.');
      return;
    }
    setSaving(true);
    setError('');
    setStatusMessage('');
    try {
      const responses = await api.post('/executions/assign', {
        execution_ids: [details.id],
        assigned_to: assignedTo === '' ? null : Number(assignedTo),
      });
      if (!Array.isArray(responses) || responses.length === 0) {
        throw new Error('The API did not return the updated assignment.');
      }
      const assignee = projectMembers.find(
        (member) => member.id === responses[0].assigned_to,
      );
      const updated = {
        ...details,
        assigned_to: responses[0].assigned_to,
        revision_number: responses[0].revision_number,
        revision_created_by: responses[0].revision_created_by,
        revision_created_by_email: currentUser?.email || null,
        revision_created_at: responses[0].revision_created_at,
        assigned_to_first_name: assignee?.first_name || null,
        assigned_to_last_name: assignee?.last_name || null,
        assigned_to_email: assignee?.email || null,
      };
      setDetails(updated);
      setAssignedTo(
        updated.assigned_to === null ? '' : String(updated.assigned_to),
      );
      onExecutionUpdated(updated.id, updated);
      setStatusMessage('ASSIGNMENT SAVED.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to save assignment.');
    } finally {
      setSaving(false);
    }
  };

  const saveExecution = async () => {
    if (!detailsLoaded) {
      throw new Error('Load execution details successfully before saving.');
    }
    const environmentPatch = {};
    dirtyEnvironmentFields.forEach((field) => {
      const schema = properties[field];
      let value = environmentDraft[field];
      const types = Array.isArray(schema.type)
        ? schema.type
        : [schema.type];
      const baseType = types.find((type) => type !== 'null');
      if (value === '' && types.includes('null')) {
        value = null;
      } else if (
        !Array.isArray(schema.enum) &&
        (baseType === 'integer' || baseType === 'number')
      ) {
        if (value === '') {
          throw new Error(`${field} must have a value.`);
        }
        value = Number(value);
        if (!Number.isFinite(value) || (baseType === 'integer' && !Number.isInteger(value))) {
          throw new Error(`${field} must be a valid ${baseType}.`);
        }
      } else if (
        !Array.isArray(schema.enum) &&
        (baseType === 'object' || baseType === 'array')
      ) {
        try {
          value = JSON.parse(value);
        } catch {
          throw new Error(`${field} must contain valid JSON.`);
        }
        if (value === null && types.includes('null')) {
          environmentPatch[field] = value;
          return;
        }
        if (
          (baseType === 'object' &&
            (value === null || Array.isArray(value) || typeof value !== 'object')) ||
          (baseType === 'array' && !Array.isArray(value))
        ) {
          throw new Error(`${field} must be a valid ${baseType}.`);
        }
      }
      environmentPatch[field] = value;
    });
    const payload = {
      execution_id: details.id,
      status_id: statusId === '' ? null : Number(statusId),
      actual_result: actualResult,
    };
    if (Object.keys(environmentPatch).length > 0) {
      payload.environment = environmentPatch;
    }
    const responses = await api.post('/executions/update', payload);
    if (!Array.isArray(responses) || responses.length === 0) {
      throw new Error('The API did not return the updated execution.');
    }
    const updated = {
      ...details,
      ...responses[0],
      revision_created_by_email: currentUser?.email || null,
      test_case_version: details.test_case_version,
    };
    if (historyOpen) {
      void loadHistory(details.id);
    }
    setDetails(updated);
    setEnvironmentDraft(updated.environment || {});
    setDirtyEnvironmentFields(new Set());
    onExecutionUpdated(updated.id, updated);
    for (const pendingAttachment of pendingAttachments) {
      const formData = new FormData();
      formData.append('file', pendingAttachment.file);
      const uploaded = await api.post(
        `/executions/${details.id}/attachments`,
        formData,
      );
      if (!Array.isArray(uploaded) || uploaded.length === 0) {
        throw new Error(
          `The API did not return the uploaded attachment "${pendingAttachment.file.name}".`,
        );
      }
      setAttachments((current) => [...current, ...uploaded]);
      setPendingAttachments((current) =>
        current.filter((attachment) => attachment.id !== pendingAttachment.id),
      );
    }
    return updated;
  };

  const handleSave = async () => {
    setSaving(true);
    setError('');
    setStatusMessage('');
    setExecutionSaved(false);
    try {
      await saveExecution();
      setExecutionSaved(true);
    } catch (requestError) {
      setError(requestError.message || 'Unable to save execution.');
    } finally {
      setSaving(false);
    }
  };

  const handleComplete = async () => {
    setCompleteConfirmationOpen(false);
    setSaving(true);
    setError('');
    setStatusMessage('');
    try {
      if (!detailsLoaded) {
        throw new Error('Load execution details successfully before completing.');
      }
      if (!completionRequirementsMet) {
        throw new Error(
          'Set a status and enter an actual result before completing this execution.',
        );
      }
      const saved = await saveExecution();
      const responses = await api.post(
        `/executions/${details.id}/complete`,
        {},
      );
      if (!Array.isArray(responses) || responses.length === 0) {
        throw new Error('The API did not return the completed execution.');
      }
      const completed = {
        ...saved,
        ...responses[0],
        revision_created_by: responses[0].completed_by,
        revision_created_by_email: currentUser?.email || null,
        revision_created_at: responses[0].revision_created_at,
      };
      setDetails(completed);
      onExecutionUpdated(completed.id, completed);
      onClose();
    } catch (requestError) {
      setError(requestError.message || 'Unable to complete execution.');
    } finally {
      setSaving(false);
    }
  };

  const handleRunningTransition = async (action) => {
    setSaving(true);
    setError('');
    setStatusMessage('');
    try {
      if (!detailsLoaded) {
        throw new Error('Load execution details successfully before changing its state.');
      }
      const state = transitionState.trim();
      if (!state) {
        throw new Error('Execution state cannot be empty.');
      }

      const currentDetails = action === 'pause' ? await saveExecution() : details;
      const responses = await api.post(
        `/executions/${details.id}/${action}`,
        { state },
      );
      if (!Array.isArray(responses) || responses.length === 0) {
        throw new Error(`The API did not return the ${action}d execution.`);
      }
      const transitioned = {
        ...currentDetails,
        ...responses[0],
        revision_created_by_email: currentUser?.email || null,
      };
      setDetails(transitioned);
      setTransitionState(action === 'pause' ? 'In progress' : 'Paused');
      onExecutionUpdated(transitioned.id, transitioned);
      setStatusMessage(
        action === 'pause' ? 'EXECUTION PAUSED.' : 'EXECUTION RESUMED.',
      );
      if (historyOpen) {
        await loadHistory();
      }
    } catch (requestError) {
      setError(
        requestError.message ||
          `Unable to ${action} execution.`,
      );
    } finally {
      setSaving(false);
    }
  };

  const loadHistory = async (executionId = details.id) => {
    const requestId = historyRequestIdRef.current + 1;
    historyRequestIdRef.current = requestId;
    setHistoryLoading(true);
    setHistoryError('');
    try {
      const allRevisions = [];
      let offset = 0;
      while (true) {
        if (historyRequestIdRef.current !== requestId) {
          return;
        }
        const revisions = await api.post(
          '/executions/history/query',
          { execution_ids: [executionId], offset, limit: 500 },
        );
        if (!Array.isArray(revisions)) {
          throw new Error('The API returned an invalid execution history.');
        }
        allRevisions.push(...revisions);
        if (revisions.length < 500) {
          break;
        }
        offset += revisions.length;
      }
      allRevisions.sort(
        (left, right) => right.revision_number - left.revision_number,
      );
      if (historyRequestIdRef.current === requestId) {
        setHistory(allRevisions);
      }
    } catch (requestError) {
      if (historyRequestIdRef.current === requestId) {
        setHistoryError(
          requestError.message || 'Unable to load execution history.',
        );
      }
    } finally {
      if (historyRequestIdRef.current === requestId) {
        setHistoryLoading(false);
      }
    }
  };

  const handleToggleHistory = async () => {
    const opening = !historyOpen;
    setHistoryOpen(opening);
    if (opening) {
      await loadHistory();
    } else {
      historyRequestIdRef.current += 1;
      setHistoryLoading(false);
    }
  };

  return (
    <div
      className="execution-dialog-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget && !saving) {
          onClose();
        }
      }}
      onKeyDown={(event) => {
        if (event.key === 'Tab') {
          const activeDialog = completeConfirmationOpen
            ? completionDialogRef.current
            : dialogRef.current;
          const focusableElements = Array.from(
            activeDialog?.querySelectorAll(
              'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
            ) || [],
          ).filter(
            (element) =>
              !element.hasAttribute('hidden') &&
              element.getAttribute('aria-hidden') !== 'true',
          );
          if (focusableElements.length === 0) {
            event.preventDefault();
            activeDialog?.focus();
          } else {
            const first = focusableElements[0];
            const last = focusableElements[focusableElements.length - 1];
            if (
              event.shiftKey &&
              (document.activeElement === first ||
                !activeDialog?.contains(document.activeElement))
            ) {
              event.preventDefault();
              last.focus();
            } else if (
              !event.shiftKey &&
              (document.activeElement === last ||
                !activeDialog?.contains(document.activeElement))
            ) {
              event.preventDefault();
              first.focus();
            }
          }
        }
        if (event.key === 'Escape' && !saving) {
          event.preventDefault();
          if (completeConfirmationOpen) {
            setCompleteConfirmationOpen(false);
          } else {
            onClose();
          }
        }
      }}
    >
      <section
        className="execution-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="execution-dialog-title"
        ref={dialogRef}
        tabIndex={-1}
      >
        <div className="execution-dialog-top">
          <header className="execution-dialog-header">
            <div>
              <p className="eyebrow">EXECUTION #{details.id}</p>
              <div className="execution-dialog-title-row">
                <h2 id="execution-dialog-title">
                  {version?.name || `TEST CASE VERSION ${details.test_case_version_id}`}
                </h2>
                <button
                  className="execution-history-trigger"
                  type="button"
                  aria-label={
                    historyOpen ? 'Hide execution history' : 'View execution history'
                  }
                  aria-expanded={historyOpen}
                  aria-controls="execution-history-popover"
                  title={
                    historyOpen ? 'Hide execution history' : 'View execution history'
                  }
                  onClick={handleToggleHistory}
                  disabled={saving}
                >
                  <VscHistory aria-hidden="true" />
                </button>
                {historyOpen && (
                  <section
                    className="execution-history execution-history-popover"
                    id="execution-history-popover"
                    aria-label="Execution revision history"
                  >
                    <h3>REVISION HISTORY</h3>
                    {historyLoading && <p>Loading revision history...</p>}
                    {historyError && (
                      <p className="error-message" role="alert">
                        {historyError}
                      </p>
                    )}
                    {!historyLoading && !historyError && history.length === 0 && (
                      <p>No revision history is available.</p>
                    )}
                    {history.map((revision) => (
                      <article
                        className="execution-history-revision"
                        key={`${revision.execution_id}-${revision.revision_number}`}
                      >
                        <h4>
                          REVISION {revision.revision_number} · {revision.action.toUpperCase()}
                        </h4>
                        <p>
                          {revision.created_by_first_name} {revision.created_by_last_name}
                          {' · '}
                          {new Date(revision.created_at).toLocaleString()}
                        </p>
                        <dl>
                          <div><dt>STATUS</dt><dd>{revision.status_id ?? 'NOT SET'}</dd></div>
                          <div><dt>ASSIGNEE</dt><dd>{revision.assigned_to ?? 'UNASSIGNED'}</dd></div>
                          <div><dt>STARTED</dt><dd>{revision.started_at ? new Date(revision.started_at).toLocaleString() : 'NO'}</dd></div>
                          <div><dt>COMPLETED</dt><dd>{revision.completed_at ? new Date(revision.completed_at).toLocaleString() : 'NO'}</dd></div>
                          <div><dt>RUNNING</dt><dd>{revision.running ? 'YES' : 'NO'}</dd></div>
                          <div><dt>STATE</dt><dd>{revision.state || 'NOT SET'}</dd></div>
                          <div className="execution-history-attachments">
                            <dt>ATTACHMENTS</dt>
                            <dd>
                              {revision.attachments.length === 0 ? 'NONE' : (
                                <ul>
                                  {revision.attachments.map((attachment) => (
                                    <li key={attachment.id}>
                                      #{attachment.id} {attachment.name}
                                      {' · '}
                                      {attachment.uploaded_at
                                        ? new Date(attachment.uploaded_at).toLocaleString()
                                        : 'UPLOAD TIME UNKNOWN'}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </dd>
                          </div>
                          <div className="execution-history-result">
                            <dt>ACTUAL RESULT</dt>
                            <dd>{revision.actual_result || 'NOT SET'}</dd>
                          </div>
                          <div className="execution-history-environment">
                            <dt>ENVIRONMENT</dt>
                            <dd><pre>{JSON.stringify(revision.environment, null, 2)}</pre></dd>
                          </div>
                        </dl>
                      </article>
                    ))}
                  </section>
                )}
              </div>
              <p>
                <span className="run-execution-dot-pair-primary">
                  {details.test_suite_name ||
                    version?.test_suite_name ||
                    execution.test_suite_name ||
                    'UNKNOWN TEST SUITE'}
                </span>
                <span
                  className="run-execution-dot-pair-separator"
                  aria-hidden="true"
                >
                  {' · '}
                </span>
                <span className="run-execution-dot-pair-secondary">
                  {version?.category_name || 'UNKNOWN CATEGORY'}
                </span>
              </p>
            </div>
            <button type="button" aria-label="Close execution details" disabled={saving} onClick={onClose}>
              <VscClose aria-hidden="true" />
            </button>
          </header>
          {executionSaved && (
            <p className="execution-dialog-save-success" role="status">
              EXECUTION SAVED.
            </p>
          )}
        </div>
        {loading ? (
          <p className="table-message">LOADING EXECUTION DETAILS...</p>
        ) : (
          <div className="execution-dialog-content" ref={dialogContentRef}>
            {error && (
              <div>
                <p className="error-message" role="alert">{error}</p>
                {!detailsLoaded && (
                  <button
                    className="technical-button technical-button-secondary"
                    type="button"
                    disabled={loading || saving}
                    onClick={() => setDetailsRetryKey((current) => current + 1)}
                  >
                    RETRY
                  </button>
                )}
              </div>
            )}
            <section className="execution-dialog-panel execution-dialog-case-data">
              <h3>TEST CASE INSTRUCTIONS</h3>
              {version?.description && (
                <div className="execution-dialog-instruction">
                  <h4>DESCRIPTION</h4>
                  <p>{version.description}</p>
                </div>
              )}
              {version?.steps && (
                <div className="execution-dialog-instruction">
                  <h4>STEPS</h4>
                  <pre>{version.steps}</pre>
                </div>
              )}
              {version?.expected_result && (
                <div className="execution-dialog-instruction">
                  <h4>EXPECTED RESULT</h4>
                  <p>{version.expected_result}</p>
                </div>
              )}
              {!version?.description && !version?.steps && !version?.expected_result && (
                <p>No test case instructions provided.</p>
              )}
            </section>
            <section className="execution-dialog-panel execution-dialog-work">
              <h3>EXECUTION DATA</h3>
              <label className="execution-dialog-field">
                <span>ACTUAL RESULT</span>
                <textarea
                  disabled={!detailsLoaded || !canEdit || saving}
                  value={actualResult}
                  onChange={(event) => setActualResult(event.target.value)}
                />
              </label>
              <label className="execution-dialog-field">
                <span>STATUS</span>
                <select
                  disabled={!detailsLoaded || !canEdit || saving}
                  value={statusId}
                  style={{
                    backgroundColor:
                      selectedStatus?.background_color || '#FFFFFF',
                    color: selectedStatus?.detail_color || '#000000',
                    borderColor: selectedStatus?.detail_color || '#000000',
                  }}
                  onChange={(event) => setStatusId(event.target.value)}
                >
                  <option value="">NOT SET</option>
                  {(version?.statuses || []).map((status) => (
                    <option
                      key={status.id}
                      value={status.id}
                      style={{
                        backgroundColor:
                          status.background_color || '#FFFFFF',
                        color: status.detail_color || '#000000',
                      }}
                    >
                      {status.name}
                    </option>
                  ))}
                </select>
              </label>
              {canAssign && (
                <label className="execution-dialog-field">
                  <span>ASSIGNEE</span>
                  <select
                    disabled={!detailsLoaded || saving || loadingProjectMembers}
                    value={assignedTo}
                    onChange={(event) => setAssignedTo(event.target.value)}
                  >
                    <option value="">UNASSIGNED</option>
                    {projectMembers.map((member) => (
                      <option key={member.id} value={member.id}>
                        {[member.first_name, member.last_name]
                          .filter(Boolean)
                          .join(' ') || member.email}
                        {member.email ? ` · ${member.email}` : ''}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {projectMembersError && canAssign && (
                <p className="error-message" role="alert">
                  Unable to load project members for assignment: {projectMembersError}
                </p>
              )}
            </section>
            {(Object.keys(properties).length > 0 ||
              Object.keys(details.environment || {}).length > 0) && (
              <section className="execution-dialog-panel execution-dialog-shapes">
                <h3>SHAPES &amp; ENVIRONMENT</h3>
              {Object.keys(properties).length > 0 && (
                <details className="execution-dialog-environment">
                  <summary>SHAPE FIELDS</summary>
                  <div className="execution-dialog-environment-fields">
              {Object.entries(properties).map(([field, schema]) => {
                const types = Array.isArray(schema.type)
                  ? schema.type
                  : [schema.type];
                const baseType = types.find((type) => type !== 'null') || 'string';
                const mutable = schema['x-mutability'] === 'mutable';
                const value = environmentDraft[field];
                const updateField = (nextValue) => {
                  if (!mutable) {
                    return;
                  }
                  setEnvironmentDraft((current) => ({
                    ...current,
                    [field]: nextValue,
                  }));
                  setDirtyEnvironmentFields((current) =>
                    new Set([...current, field]),
                  );
                };
                return (
                  <label className="execution-dialog-field" key={field}>
                    <span>
                      {field}
                      {types.includes('null') ? ' · OPTIONAL' : ''}
                      {!mutable ? ' · IMMUTABLE' : ''}
                    </span>
                    {Array.isArray(schema.enum) ? (
                      <select
                        disabled={!detailsLoaded || !canEdit || !mutable || saving}
                        value={
                          value === null && types.includes('null')
                            ? 'null'
                            : schema.enum.findIndex(
                                (option) =>
                                  JSON.stringify(option) ===
                                  JSON.stringify(value),
                              )
                        }
                        onChange={(event) =>
                          updateField(
                            event.target.value === 'null'
                              ? null
                              : schema.enum[Number(event.target.value)],
                          )
                        }
                      >
                        {types.includes('null') && (
                          <option value="null">NULL</option>
                        )}
                        {schema.enum.map((option, index) => (
                          <option
                            key={`${index}-${JSON.stringify(option)}`}
                            value={index}
                          >
                            {String(option)}
                          </option>
                        ))}
                      </select>
                    ) : baseType === 'boolean' ? (
                      <select
                        disabled={!detailsLoaded || !canEdit || !mutable || saving}
                        value={value === null || value === undefined ? '' : String(value)}
                        onChange={(event) =>
                          updateField(
                            event.target.value === ''
                              ? null
                              : event.target.value === 'true',
                          )
                        }
                      >
                        {types.includes('null') && <option value="">NULL</option>}
                        <option value="true">TRUE</option>
                        <option value="false">FALSE</option>
                      </select>
                    ) : baseType === 'object' || baseType === 'array' ? (
                      <textarea
                        disabled={!detailsLoaded || !canEdit || !mutable || saving}
                        value={
                          typeof value === 'string'
                            ? value
                            : JSON.stringify(
                                value === null
                                  ? null
                                  : value ??
                                      (baseType === 'array' ? [] : {}),
                                null,
                                2,
                              )
                        }
                        onChange={(event) => updateField(event.target.value)}
                      />
                    ) : (
                      <input
                        type={baseType === 'integer' || baseType === 'number' ? 'number' : 'text'}
                        step={baseType === 'integer' ? '1' : 'any'}
                        disabled={!detailsLoaded || !canEdit || !mutable || saving}
                        value={value ?? ''}
                        onChange={(event) => updateField(event.target.value)}
                      />
                    )}
                  </label>
                );
              })}
                  </div>
                </details>
              )}
              {Object.keys(properties).length === 0 &&
                Object.keys(details.environment || {}).length > 0 && (
                  <details className="execution-dialog-environment">
                    <summary>SHAPE VALUES</summary>
                    <pre>{JSON.stringify(details.environment, null, 2)}</pre>
                  </details>
                )}
              </section>
            )}
            <section className="execution-dialog-panel execution-dialog-attachments">
              <h3>ATTACHMENTS</h3>
              {attachments.length > 0 && (
                <ul className="execution-dialog-attachment-list">
                  {attachments.map((attachment) => (
                    <li key={attachment.id}>
                      <span className="execution-dialog-attachment-mark" aria-hidden="true">
                        FILE
                      </span>
                      <span className="execution-dialog-attachment-name">
                        {attachment.name}
                      </span>
                      <span className="execution-dialog-attachment-state">
                        SAVED
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {pendingAttachments.length > 0 && (
                <ul className="execution-dialog-pending-attachments">
                  {pendingAttachments.map((attachment) => (
                    <li key={attachment.id}>
                      <span className="execution-dialog-attachment-mark" aria-hidden="true">
                        FILE
                      </span>
                      <span className="execution-dialog-attachment-name">
                        {attachment.file.name}
                      </span>
                      <span className="execution-dialog-attachment-state">
                        PENDING
                      </span>
                      <button
                        type="button"
                        disabled={!detailsLoaded || saving}
                        aria-label={`Remove ${attachment.file.name}`}
                        onClick={() =>
                          setPendingAttachments((current) =>
                            current.filter((item) => item.id !== attachment.id),
                          )
                        }
                      >
                        REMOVE
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {canEdit && (
                <label className="execution-dialog-attachment-upload">
                  <span className="execution-dialog-attachment-upload-title">
                    ADD FILES TO THIS EXECUTION
                  </span>
                  <span className="execution-dialog-attachment-upload-hint">
                    Select one or more files. They will be uploaded when you save.
                  </span>
                  <input
                    type="file"
                    multiple
                    disabled={!detailsLoaded || saving}
                    onChange={(event) => {
                      const selectedFiles = Array.from(event.target.files || []);
                      if (selectedFiles.length > 0) {
                        setPendingAttachments((current) => [
                          ...current,
                          ...selectedFiles.map((file) => ({
                            id: attachmentIdRef.current++,
                            file,
                          })),
                        ]);
                      }
                      event.target.value = '';
                    }}
                  />
                </label>
              )}
              {attachments.length === 0 && pendingAttachments.length === 0 && (
                <p className="execution-dialog-attachments-empty">
                  No files attached to this execution.
                </p>
              )}
            </section>
            <dl className="execution-dialog-metadata">
              <div><dt>VERSION</dt><dd>#{details.test_case_version_id}</dd></div>
              <div><dt>ASSIGNED TO</dt><dd>{details.assigned_to_email || (details.assigned_to ? `USER ${details.assigned_to}` : 'UNASSIGNED')}</dd></div>
              <div><dt>CREATED BY</dt><dd>{details.created_by_email || `USER ${details.created_by}`}</dd></div>
              <div><dt>STARTED BY</dt><dd>{details.started_by_email || (details.started_by ? `USER ${details.started_by}` : 'NOT STARTED')}</dd></div>
              <div><dt>LAST REVISION BY</dt><dd>{details.revision_created_by_email || (details.revision_created_by ? `USER ${details.revision_created_by}` : 'NO REVISION')}</dd></div>
              <div><dt>STATUS SET</dt><dd>{version?.status_set_id ? `#${version.status_set_id}` : 'NOT AVAILABLE'}</dd></div>
              <div><dt>STARTED AT</dt><dd>{details.started_at ? new Date(details.started_at).toLocaleString() : 'NOT STARTED'}</dd></div>
              <div><dt>EXECUTION STATE</dt><dd>{details.running ? 'RUNNING' : 'STOPPED'} · {details.state || 'NOT SET'}</dd></div>
              <div><dt>LAST REVISION AT</dt><dd>{details.revision_created_at ? new Date(details.revision_created_at).toLocaleString() : 'NOT AVAILABLE'}</dd></div>
              <div><dt>COMPLETED AT</dt><dd>{details.completed_at ? new Date(details.completed_at).toLocaleString() : 'INCOMPLETE'}</dd></div>
              <div><dt>VALIDITY</dt><dd>{details.valid ? 'VALID' : 'INVALIDATED'}</dd></div>
            </dl>
            {(canPause || canResume) && (
              <label className="execution-dialog-field execution-dialog-transition-state">
                <span>
                  STATE AFTER {canPause ? 'PAUSING' : 'RESUMING'}
                </span>
                <input
                  type="text"
                  maxLength={255}
                  value={transitionState}
                  disabled={saving || !detailsLoaded}
                  onChange={(event) => setTransitionState(event.target.value)}
                />
              </label>
            )}
            <section>
              <h3>RELATED EXECUTIONS</h3>
              {(details.references || []).length === 0 ? (
                <p>No related executions.</p>
              ) : (
                details.references.map((group) => (
                  <p key={group.reference_type}>
                    {group.reference_type}: {group.references.map((reference) => `#${reference.execution_id} ↔ #${reference.related_execution_id}`).join(', ')}
                  </p>
                ))
              )}
            </section>
            {!canEdit && details.started_at && !details.valid && (
              <p>This execution is invalidated and read-only.</p>
            )}
            {statusMessage && <p role="status">{statusMessage}</p>}
          </div>
        )}
        <footer className="execution-dialog-actions" ref={dialogFooterRef}>
          <button
            className="technical-button technical-button-secondary execution-dialog-action"
            type="button"
            aria-label="Close execution"
            title="Close execution"
            disabled={saving}
            onClick={onClose}
          >
            <VscClose className="execution-dialog-action-icon" aria-hidden="true" />
            <span className="execution-dialog-action-label">CLOSE</span>
          </button>
          {canEdit && (
            <button
              className="technical-button execution-dialog-action"
              type="button"
              disabled={saving || !detailsLoaded}
              onClick={handleSave}
            >
              <VscSave className="execution-dialog-action-icon" aria-hidden="true" />
              <span className="execution-dialog-action-label">
                {saving ? 'SAVING...' : 'SAVE EXECUTION'}
              </span>
            </button>
          )}
          {canPause && (
            <button
              className="technical-button technical-button-secondary execution-dialog-action"
              type="button"
              disabled={saving || !detailsLoaded || !transitionState.trim()}
              onClick={() => handleRunningTransition('pause')}
              title="Save current changes and pause active-time accumulation"
            >
              <VscDebugPause className="execution-dialog-action-icon" aria-hidden="true" />
              <span className="execution-dialog-action-label">
                {saving ? 'PAUSING...' : 'PAUSE'}
              </span>
            </button>
          )}
          {canResume && (
            <button
              className="technical-button execution-dialog-action"
              type="button"
              disabled={saving || !detailsLoaded || !transitionState.trim()}
              onClick={() => handleRunningTransition('resume')}
              title="Resume active-time accumulation"
            >
              <VscDebugContinue className="execution-dialog-action-icon" aria-hidden="true" />
              <span className="execution-dialog-action-label">
                {saving ? 'RESUMING...' : 'RESUME'}
              </span>
            </button>
          )}
          {canComplete && (
            <button
              className="technical-button execution-dialog-action execution-dialog-complete-action"
              type="button"
              disabled={saving || !detailsLoaded || !completionRequirementsMet}
              onClick={() => setCompleteConfirmationOpen(true)}
              title={
                !completionRequirementsMet
                  ? 'Set a status and enter an actual result before completing.'
                  : 'Complete this execution'
              }
            >
              <VscCheck className="execution-dialog-action-icon" aria-hidden="true" />
              <span className="execution-dialog-action-label">
                {saving ? 'SAVING...' : 'COMPLETE'}
              </span>
            </button>
          )}
          {canAssign && assignmentChanged && (
            <button
              className="technical-button execution-dialog-action"
              type="button"
              disabled={!detailsLoaded || saving || loadingProjectMembers || Boolean(projectMembersError)}
              onClick={handleSaveAssignment}
            >
              <VscAccount className="execution-dialog-action-icon" aria-hidden="true" />
              <span className="execution-dialog-action-label">
                {saving ? 'SAVING...' : 'SAVE ASSIGNMENT'}
              </span>
            </button>
          )}
        </footer>
        {completeConfirmationOpen && (
          <div className="execution-complete-confirmation">
            <section
              className="execution-complete-confirmation-panel"
              role="alertdialog"
              aria-modal="true"
              aria-labelledby="execution-complete-confirmation-title"
              aria-describedby="execution-complete-confirmation-description"
              ref={completionDialogRef}
              tabIndex={-1}
            >
              <h3 id="execution-complete-confirmation-title">
                Complete this execution?
              </h3>
              <p id="execution-complete-confirmation-description">
                Completing it closes the execution permanently. You will no
                longer be able to change its results or add attachments.
              </p>
              <div className="execution-complete-confirmation-actions">
                <button
                  className="technical-button technical-button-secondary"
                  type="button"
                  autoFocus
                  disabled={saving}
                  onClick={() => setCompleteConfirmationOpen(false)}
                >
                  GO BACK
                </button>
                <button
                  className="technical-button execution-dialog-complete-action"
                  type="button"
                  disabled={saving || !completionRequirementsMet}
                  onClick={handleComplete}
                >
                  COMPLETE EXECUTION
                </button>
              </div>
            </section>
          </div>
        )}
      </section>
    </div>
  );
}

function RunExecutionsPage({ currentUser }) {
  const { runId: runIdParam } = useParams();
  const runId = Number(runIdParam);
  const navigate = useNavigate();
  const [run, setRun] = useState(null);
  const [project, setProject] = useState(null);
  const [runAnalytics, setRunAnalytics] = useState(null);
  const [runEnvironmentAnalytics, setRunEnvironmentAnalytics] = useState(null);
  const [runAnalyticsLoading, setRunAnalyticsLoading] = useState(true);
  const [runAnalyticsError, setRunAnalyticsError] = useState('');
  const [runEnvironmentAnalyticsLoading, setRunEnvironmentAnalyticsLoading] =
    useState(true);
  const [runEnvironmentAnalyticsError, setRunEnvironmentAnalyticsError] =
    useState('');
  const [runAnalyticsRetryKey, setRunAnalyticsRetryKey] = useState(0);
  const [categoryAggregationsOpen, setCategoryAggregationsOpen] =
    useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retryKey, setRetryKey] = useState(0);
  const [environmentSearch, setEnvironmentSearch] = useState('');
  const [testCaseSearch, setTestCaseSearch] = useState('');
  const [suiteSearch, setSuiteSearch] = useState('');
  const [categorySearch, setCategorySearch] = useState('');
  const [assigneeSearch, setAssigneeSearch] = useState('');
  const [selectedEnvironments, setSelectedEnvironments] = useState(null);
  const [selectedSuites, setSelectedSuites] = useState(null);
  const [selectedCategories, setSelectedCategories] = useState(null);
  const [selectedAssignees, setSelectedAssignees] = useState(null);
  const [selectedExecutionIds, setSelectedExecutionIds] = useState(new Set());
  const [assignmentUsers, setAssignmentUsers] = useState([]);
  const [assignmentUsersLoading, setAssignmentUsersLoading] = useState(false);
  const [assignmentUsersError, setAssignmentUsersError] = useState('');
  const [bulkAssigneeId, setBulkAssigneeId] = useState(
    currentUser?.id ? String(currentUser.id) : '',
  );
  const [bulkAssigneeQuery, setBulkAssigneeQuery] = useState('');
  const [bulkAssigneeOpen, setBulkAssigneeOpen] = useState(false);
  const [bulkAssigneeActiveIndex, setBulkAssigneeActiveIndex] = useState(-1);
  const [bulkActionsOpen, setBulkActionsOpen] = useState(true);
  const [executionExportBusy, setExecutionExportBusy] = useState(false);
  const [executionExportError, setExecutionExportError] = useState('');
  const [expandedEnvironments, setExpandedEnvironments] = useState(new Set());
  const [selectedExecutionId, setSelectedExecutionId] = useState(null);
  const [executionActionBusy, setExecutionActionBusy] = useState(false);
  const [executionActionError, setExecutionActionError] = useState('');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [hiddenEnvironmentFields, setHiddenEnvironmentFields] = useState(
    readHiddenEnvironmentFields,
  );
  const [preferencesOpen, setPreferencesOpen] = useState(false);
  const [environmentPreferencesOpen, setEnvironmentPreferencesOpen] =
    useState(false);
  const [preferencesError, setPreferencesError] = useState('');
  const [headerScreenshotBusy, setHeaderScreenshotBusy] = useState(false);
  const [headerScreenshotButtonFlash, setHeaderScreenshotButtonFlash] =
    useState(false);
  const [headerScreenshotCopied, setHeaderScreenshotCopied] = useState(false);
  const [headerScreenshotError, setHeaderScreenshotError] = useState('');
  const [headerScreenshotFlashKey, setHeaderScreenshotFlashKey] = useState(0);
  const runHeaderRef = useRef(null);
  const runHeaderSlotRef = useRef(null);
  const runHeaderElementRef = useRef(null);
  const runHeaderContentRef = useRef(null);
  const runCompactHeaderRef = useRef(null);
  const closePreferences = useCallback(() => setPreferencesOpen(false), []);
  useClickOutside(runHeaderRef, preferencesOpen, closePreferences);

  useEffect(() => {
    if (!headerScreenshotCopied) {
      return undefined;
    }
    const timeoutId = window.setTimeout(
      () => setHeaderScreenshotCopied(false),
      5000,
    );
    return () => window.clearTimeout(timeoutId);
  }, [headerScreenshotCopied]);

  useEffect(() => {
    if (!headerScreenshotButtonFlash) {
      return undefined;
    }
    const timeoutId = window.setTimeout(
      () => setHeaderScreenshotButtonFlash(false),
      1000,
    );
    return () => window.clearTimeout(timeoutId);
  }, [headerScreenshotButtonFlash]);

  useLayoutEffect(() => {
    const slot = runHeaderSlotRef.current;
    const header = runHeaderElementRef.current;
    const content = runHeaderContentRef.current;
    const compactHeader = runCompactHeaderRef.current;
    if (!slot || !header || !content || !compactHeader) {
      return undefined;
    }
    let frameId = 0;
    let hideTimeoutId = 0;
    const revealHysteresis = 8;
    const transitionDuration = 500;
    const getStickyTop = () => {
      const shell = header.closest('.authenticated-shell');
      return shell?.classList.contains('app-header-hidden')
        ? 0
        : 54;
    };
    const setCompactHeaderPosition = () => {
      const rect = slot.getBoundingClientRect();
      compactHeader.style.left = `${rect.left}px`;
      compactHeader.style.width = `${rect.width}px`;
    };
    const showCompactHeader = () => {
      if (hideTimeoutId) {
        window.clearTimeout(hideTimeoutId);
        hideTimeoutId = 0;
      }
      setCompactHeaderPosition();
      delete compactHeader.dataset.hidden;
      delete compactHeader.dataset.hiding;
      compactHeader.dataset.visible = 'true';
    };
    const hideCompactHeader = () => {
      if (
        compactHeader.dataset.visible !== 'true' ||
        compactHeader.dataset.hiding === 'true'
      ) {
        return;
      }
      delete compactHeader.dataset.visible;
      compactHeader.dataset.hiding = 'true';
      hideTimeoutId = window.setTimeout(() => {
        hideTimeoutId = 0;
        if (compactHeader.dataset.hiding === 'true') {
          compactHeader.dataset.hidden = 'true';
          delete compactHeader.dataset.hiding;
        }
      }, transitionDuration);
    };

    compactHeader.dataset.hidden = 'true';
    const updateCompactHeader = () => {
      const stickyTop = getStickyTop();
      const headerBottom = header.getBoundingClientRect().bottom;
      const isActive =
        compactHeader.dataset.visible === 'true' ||
        compactHeader.dataset.hiding === 'true';
      const shouldShow = isActive
        ? headerBottom <= stickyTop + revealHysteresis
        : headerBottom <= stickyTop;
      if (shouldShow) {
        showCompactHeader();
      } else {
        hideCompactHeader();
      }
    };
    const scheduleHeaderUpdate = () => {
      if (frameId) {
        return;
      }
      frameId = window.requestAnimationFrame(() => {
        frameId = 0;
        updateCompactHeader();
      });
    };
    const handleResize = () => {
      scheduleHeaderUpdate();
    };

    updateCompactHeader();
    window.addEventListener('scroll', scheduleHeaderUpdate, { passive: true });
    window.addEventListener('resize', handleResize);
    const shell = header.closest('.authenticated-shell');
    const shellObserver = shell
      ? new MutationObserver(scheduleHeaderUpdate)
      : null;
    shellObserver?.observe(shell, {
      attributes: true,
      attributeFilter: ['class'],
    });
    const resizeObserver = new ResizeObserver(scheduleHeaderUpdate);
    resizeObserver.observe(header);
    resizeObserver.observe(content);
    return () => {
      window.removeEventListener('scroll', scheduleHeaderUpdate);
      window.removeEventListener('resize', handleResize);
      delete compactHeader.dataset.hidden;
      delete compactHeader.dataset.visible;
      delete compactHeader.dataset.hiding;
      compactHeader.style.left = '';
      compactHeader.style.width = '';
      shellObserver?.disconnect();
      resizeObserver.disconnect();
      if (hideTimeoutId) {
        window.clearTimeout(hideTimeoutId);
      }
      if (frameId) {
        window.cancelAnimationFrame(frameId);
      }
    };
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        ENVIRONMENT_FIELDS_STORAGE_KEY,
        JSON.stringify(hiddenEnvironmentFields),
      );
      window.localStorage.removeItem(LEGACY_ENVIRONMENT_FIELDS_STORAGE_KEY);
      setPreferencesError('');
    } catch {
      setPreferencesError('Unable to save environment field preferences locally.');
    }
  }, [hiddenEnvironmentFields]);

  useEffect(() => {
    let active = true;
    if (!Number.isInteger(runId) || runId <= 0) {
      setError('The selected run is invalid.');
      setLoading(false);
      return () => {
        active = false;
      };
    }

    setLoading(true);
    setError('');
    api
      .post('/runs/query', {
        queries: [{ run_id: [runId] }],
        offset: 0,
        limit: 1,
      })
      .then(async (runs) => {
        if (!active) {
          return;
        }
        if (runs.length === 0) {
          setError('The selected run is unavailable.');
          return;
        }
        const selectedRun = runs[0];
        const projects = await api.post(
          '/projects/query',
          {
            queries: [{ id: selectedRun.project_id }],
            offset: 0,
            limit: 1,
          },
        );
        if (!active) {
          return;
        }
        setRun(selectedRun);
        setProject(projects[0] || null);
        setExpandedEnvironments(
          new Set(
            selectedRun.executions.map((execution) =>
              environmentKey(execution),
            ),
          ),
        );
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || 'Unable to load run executions.');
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
  }, [runId, retryKey]);

  useEffect(() => {
    let active = true;
    if (!run?.project_id) {
      setAssignmentUsers([]);
      setAssignmentUsersLoading(false);
      setAssignmentUsersError('');
      setBulkAssigneeId('');
      return () => {
        active = false;
      };
    }

    setAssignmentUsers([]);
    setAssignmentUsersLoading(true);
    setAssignmentUsersError('');
    setBulkAssigneeId('');
    setBulkAssigneeQuery('');
    const loadProjectMembers = async () => {
      const memberships = [];
      const pageSize = 500;
      for (let offset = 0; ; offset += pageSize) {
        const page = await api.post('/project-memberships/query', {
          queries: [{ project_id: [run.project_id] }],
          offset,
          limit: pageSize,
        });
        if (!Array.isArray(page)) {
          throw new Error('Project membership query returned an invalid response.');
        }
        memberships.push(...page);
        if (page.length < pageSize) {
          break;
        }
      }

      const usersById = new Map();
      memberships.forEach((membership) => {
        usersById.set(membership.user_id, {
          id: membership.user_id,
          first_name: membership.user_first_name,
          last_name: membership.user_last_name,
          email: membership.user_email,
        });
      });
      const users = [...usersById.values()].sort((first, second) => {
        if (first.id === currentUser?.id) return -1;
        if (second.id === currentUser?.id) return 1;
        const firstName = `${first.first_name || ''} ${first.last_name || ''} ${first.email || ''}`;
        const secondName = `${second.first_name || ''} ${second.last_name || ''} ${second.email || ''}`;
        return firstName.localeCompare(secondName);
      });

      if (active) {
        setAssignmentUsers(users);
        setBulkAssigneeId(
          users.some((user) => user.id === currentUser?.id)
            ? String(currentUser.id)
            : '',
        );
      }
    };

    loadProjectMembers()
      .catch((requestError) => {
        if (active) {
          setAssignmentUsersError(
            requestError.message || 'Unable to load project members.',
          );
        }
      })
      .finally(() => {
        if (active) {
          setAssignmentUsersLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [run?.project_id, currentUser?.id]);

  useEffect(() => {
    let active = true;
    if (!Number.isInteger(runId) || runId <= 0) {
      setRunAnalyticsError('The selected run is invalid.');
      setRunAnalyticsLoading(false);
      return () => {
        active = false;
      };
    }

    setRunAnalytics(null);
    setRunAnalyticsError('');
    setRunAnalyticsLoading(true);
    api
      .post(`/analytics/runs/${runId}/categories/query`, {})
      .then((response) => {
        if (!Array.isArray(response) || response.length === 0) {
          throw new Error('Run analytics returned an invalid response.');
        }
        if (active) {
          setRunAnalytics(response[0]);
        }
      })
      .catch((requestError) => {
        if (active) {
          setRunAnalyticsError(
            requestError.message || 'Unable to load run analytics.',
          );
        }
      })
      .finally(() => {
        if (active) {
          setRunAnalyticsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [runId, runAnalyticsRetryKey]);

  useEffect(() => {
    let active = true;
    if (!Number.isInteger(runId) || runId <= 0) {
      setRunEnvironmentAnalyticsError('The selected run is invalid.');
      setRunEnvironmentAnalyticsLoading(false);
      return () => {
        active = false;
      };
    }

    setRunEnvironmentAnalytics(null);
    setRunEnvironmentAnalyticsError('');
    setRunEnvironmentAnalyticsLoading(true);
    api
      .post(`/analytics/runs/${runId}/environments/query`, {})
      .then((response) => {
        if (!Array.isArray(response) || response.length === 0) {
          throw new Error('Run environment analytics returned an invalid response.');
        }
        if (active) {
          setRunEnvironmentAnalytics(response[0]);
        }
      })
      .catch((requestError) => {
        if (active) {
          setRunEnvironmentAnalyticsError(
            requestError.message || 'Unable to load run environment analytics.',
          );
        }
      })
      .finally(() => {
        if (active) {
          setRunEnvironmentAnalyticsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [runId, runAnalyticsRetryKey]);

  const executions = useMemo(() => run?.executions || [], [run]);
  const allExecutionsSelected =
    executions.length > 0 &&
    executions.every((execution) => selectedExecutionIds.has(execution.id));
  const someExecutionsSelected =
    !allExecutionsSelected &&
    executions.some((execution) => selectedExecutionIds.has(execution.id));
  const environmentRegex = useMemo(
    () => compileRegex(environmentSearch),
    [environmentSearch],
  );
  const testCaseRegex = useMemo(
    () => compileRegex(testCaseSearch),
    [testCaseSearch],
  );
  const suiteRegex = useMemo(() => compileRegex(suiteSearch), [suiteSearch]);
  const categoryRegex = useMemo(
    () => compileRegex(categorySearch),
    [categorySearch],
  );
  const assigneeRegex = useMemo(
    () => compileRegex(assigneeSearch),
    [assigneeSearch],
  );
  const environmentShapeOptions = useMemo(() => {
    const shapes = new Map();
    executions.forEach((execution) => {
      const version = execution.test_case_version;
      const key = environmentShapeKey(version);
      if (!shapes.has(key)) {
        shapes.set(key, {
          key,
          label:
            key === 'none' ? 'NO ENVIRONMENT SHAPE' : `SHAPE #${key}`,
          fields: new Set(),
        });
      }
      const shape = shapes.get(key);
      const properties = version?.environment_shape?.properties;
      if (properties && typeof properties === 'object') {
        Object.keys(properties).forEach((field) => shape.fields.add(field));
      }
      if (
        execution.environment &&
        typeof execution.environment === 'object' &&
        !Array.isArray(execution.environment)
      ) {
        Object.keys(execution.environment).forEach((field) =>
          shape.fields.add(field),
        );
      }
    });
    return [...shapes.values()]
      .map((shape) => ({
        ...shape,
        fields: [...shape.fields].sort((left, right) =>
          left.localeCompare(right, undefined, { sensitivity: 'base' }),
        ),
      }))
      .sort((left, right) =>
        left.label.localeCompare(right.label, undefined, {
          sensitivity: 'base',
        }),
      );
  }, [executions]);
  const environmentAggregateGroups = useMemo(() => {
    const groups = new Map();
    (runEnvironmentAnalytics?.environments || []).forEach((aggregate) => {
      const shapeKey =
        aggregate.environment_shape_id === null
          ? 'none'
          : String(aggregate.environment_shape_id);
      if (!groups.has(shapeKey)) {
        const shape = environmentShapeOptions.find(
          (option) => option.key === shapeKey,
        );
        groups.set(shapeKey, {
          key: shapeKey,
          label: shape?.label || (
            shapeKey === 'none' ? 'NO ENVIRONMENT SHAPE' : `SHAPE #${shapeKey}`
          ),
          fields:
            shape?.fields ||
            [...new Set(
              (runEnvironmentAnalytics?.environments || [])
                .filter(
                  (item) =>
                    (item.environment_shape_id === null
                      ? 'none'
                      : String(item.environment_shape_id)) === shapeKey,
                )
                .flatMap((item) => Object.keys(item.environment || {})),
            )].sort((left, right) =>
              left.localeCompare(right, undefined, { sensitivity: 'base' }),
            ),
          environments: [],
        });
      }
      groups.get(shapeKey).environments.push(aggregate);
    });

    return [...groups.values()].map((group) => {
      const hiddenFields = new Set(
        hiddenFieldsForShape(hiddenEnvironmentFields, group.key),
      );
      return {
        ...group,
        fields: group.fields.filter((field) => !hiddenFields.has(field)),
      };
    });
  }, [
    environmentShapeOptions,
    hiddenEnvironmentFields,
    runEnvironmentAnalytics,
  ]);
  const environmentGroups = useMemo(() => {
    const groups = new Map();
    executions.forEach((execution) => {
      const key = environmentKey(execution);
      const shapeKey = environmentShapeKey(execution.test_case_version);
      const shapeLabel =
        shapeKey === 'none' ? 'NO ENVIRONMENT SHAPE' : `SHAPE #${shapeKey}`;
      const hiddenFieldSet = new Set(
        hiddenFieldsForShape(hiddenEnvironmentFields, shapeKey),
      );
      if (!groups.has(key)) {
        const fields =
          execution.environment &&
          typeof execution.environment === 'object' &&
          !Array.isArray(execution.environment)
            ? Object.entries(execution.environment).filter(
                ([name]) => !hiddenFieldSet.has(name),
              )
            : [];
        groups.set(key, {
          key,
          environment: execution.environment,
          shapeLabel,
          label: environmentLabel(
            execution.environment,
            hiddenFieldSet,
          ),
          shapeKey,
          fields,
          executions: [],
        });
      }
      groups.get(key).executions.push(execution);
    });
    return [...groups.values()].sort((left, right) => {
      const shapeOrder = left.shapeLabel.localeCompare(
        right.shapeLabel,
        undefined,
        { sensitivity: 'base' },
      );
      return shapeOrder || left.label.localeCompare(right.label, undefined, {
        sensitivity: 'base',
      });
    });
  }, [executions, hiddenEnvironmentFields]);

  const searchMatchedExecutions = useMemo(() => {
    if (environmentRegex.error || testCaseRegex.error) {
      return [];
    }
    return executions.filter(
      (execution) =>
        environmentSearchMatches(
          execution.environment,
          environmentRegex.expression,
        ) &&
        (!testCaseRegex.expression ||
          testCaseRegex.expression.test(executionCaseName(execution))),
    );
  }, [
    executions,
    environmentRegex.error,
    environmentRegex.expression,
    testCaseRegex.error,
    testCaseRegex.expression,
  ]);
  const suiteOptions = useMemo(
    () => {
      const availableSuites = new Set(
        searchMatchedExecutions
          .filter(
            (execution) =>
              (selectedEnvironments === null ||
                selectedEnvironments.includes(environmentKey(execution))) &&
              (selectedCategories === null ||
                selectedCategories.includes(executionCategoryName(execution))) &&
              (selectedAssignees === null ||
                selectedAssignees.includes(executionAssigneeValue(execution))),
          )
          .map(executionSuiteName),
      );
      return makeFilterOptions(
        searchMatchedExecutions.map(executionSuiteName),
        selectedSuites,
      ).map((option) => ({
        ...option,
        available: availableSuites.has(option.value),
      }));
    },
    [
      searchMatchedExecutions,
      selectedEnvironments,
      selectedAssignees,
      selectedCategories,
      selectedSuites,
    ],
  );
  const categoryOptions = useMemo(
    () => {
      const availableCategories = new Set(
        searchMatchedExecutions
          .filter(
            (execution) =>
              (selectedEnvironments === null ||
                selectedEnvironments.includes(environmentKey(execution))) &&
              (selectedSuites === null ||
                selectedSuites.includes(executionSuiteName(execution))) &&
              (selectedAssignees === null ||
                selectedAssignees.includes(executionAssigneeValue(execution))),
          )
          .map(executionCategoryName),
      );
      return makeFilterOptions(
        searchMatchedExecutions.map(executionCategoryName),
        selectedCategories,
      ).map((option) => ({
        ...option,
        available: availableCategories.has(option.value),
      }));
    },
    [
      searchMatchedExecutions,
      selectedEnvironments,
      selectedAssignees,
      selectedCategories,
      selectedSuites,
    ],
  );
  const assigneeOptions = useMemo(
    () => {
      const labels = new Map([
        [UNASSIGNED, 'UNASSIGNED'],
        ...executions
          .filter((execution) => execution.assigned_to !== null)
          .map((execution) => [
            String(execution.assigned_to),
            assigneeLabel(execution),
          ]),
      ]);
      const availableAssignees = new Set(
        searchMatchedExecutions
          .filter(
            (execution) =>
              (selectedEnvironments === null ||
                selectedEnvironments.includes(environmentKey(execution))) &&
              (selectedSuites === null ||
                selectedSuites.includes(executionSuiteName(execution))) &&
              (selectedCategories === null ||
                selectedCategories.includes(executionCategoryName(execution))),
          )
          .map(executionAssigneeValue),
      );
      return makeFilterOptions(
        searchMatchedExecutions.map(executionAssigneeValue),
        selectedAssignees,
        labels,
      ).map((option) => ({
        ...option,
        available: availableAssignees.has(option.value),
      }));
    },
    [
      executions,
      searchMatchedExecutions,
      selectedEnvironments,
      selectedAssignees,
      selectedCategories,
      selectedSuites,
    ],
  );
  const environmentOptions = useMemo(() => {
    const environmentGroupsByKey = new Map(
      environmentGroups.map((group) => [group.key, group]),
    );
    const availableEnvironments = new Set(
      searchMatchedExecutions
        .filter(
          (execution) =>
            (selectedSuites === null ||
              selectedSuites.includes(executionSuiteName(execution))) &&
            (selectedCategories === null ||
              selectedCategories.includes(executionCategoryName(execution))) &&
            (selectedAssignees === null ||
              selectedAssignees.includes(executionAssigneeValue(execution))),
        )
        .map(environmentKey),
    );
    const labels = new Map(
      Array.from(environmentGroupsByKey, ([key, group]) => [
        key,
        group.label,
      ]),
    );
    return makeFilterOptions(
      searchMatchedExecutions.map(environmentKey),
      selectedEnvironments,
      labels,
      'UNAVAILABLE ENVIRONMENT',
    ).map((option) => ({
      ...option,
      available: availableEnvironments.has(option.value),
      environment: environmentGroupsByKey.get(option.value)?.environment,
    }));
  }, [
    environmentGroups,
    searchMatchedExecutions,
    selectedAssignees,
    selectedCategories,
    selectedEnvironments,
    selectedSuites,
  ]);

  const visibleEnvironmentGroups = useMemo(
    () =>
      environmentGroups
        .filter(
          (group) =>
            !environmentRegex.error &&
            (selectedEnvironments === null ||
              selectedEnvironments.includes(group.key)) &&
            environmentSearchMatches(
              group.environment,
              environmentRegex.expression,
            ),
        )
        .map((group) => {
          const visibleExecutions = group.executions.filter((execution) => {
            const suiteName = executionSuiteName(execution);
            const categoryName = executionCategoryName(execution);
            const caseName = executionCaseName(execution);
            const assignee = executionAssigneeValue(execution);
            return (
              (selectedSuites === null ||
                selectedSuites.includes(suiteName)) &&
              (selectedCategories === null ||
                selectedCategories.includes(categoryName)) &&
              !testCaseRegex.error &&
              (!testCaseRegex.expression ||
                testCaseRegex.expression.test(caseName)) &&
              (selectedAssignees === null ||
                selectedAssignees.includes(assignee))
            );
          });
          const categories = new Map();
          visibleExecutions.forEach((execution) => {
            const name =
              execution.test_case_version?.category_name || 'UNKNOWN CATEGORY';
            if (!categories.has(name)) {
              categories.set(name, []);
            }
            categories.get(name).push(execution);
          });
          return {
            ...group,
            categories: [...categories.entries()]
              .sort(([left], [right]) =>
                left.localeCompare(right, undefined, { sensitivity: 'base' }),
              )
              .map(([name, categoryExecutions]) => ({
                name,
                executions: categoryExecutions.sort((left, right) =>
                  (
                    left.test_case_version?.name ||
                    `TEST CASE VERSION ${left.test_case_version_id}`
                  ).localeCompare(
                    right.test_case_version?.name ||
                      `TEST CASE VERSION ${right.test_case_version_id}`,
                    undefined,
                    { sensitivity: 'base' },
                  ),
                ),
              })),
          };
        })
        .filter((group) => group.categories.length > 0),
    [
      environmentGroups,
      environmentRegex.error,
      environmentRegex.expression,
      selectedEnvironments,
      testCaseRegex.error,
      testCaseRegex.expression,
      selectedAssignees,
      selectedCategories,
      selectedSuites,
    ],
  );

  const toggleSetValue = (setter, id) =>
    setter((current) => {
      const next = new Set(current);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });

  const clearFilters = () => {
    setEnvironmentSearch('');
    setTestCaseSearch('');
    setSuiteSearch('');
    setCategorySearch('');
    setAssigneeSearch('');
    setSelectedEnvironments(null);
    setSelectedSuites(null);
    setSelectedCategories(null);
    setSelectedAssignees(null);
  };
  const hasActiveFilters =
    Boolean(environmentSearch) ||
    Boolean(testCaseSearch) ||
    Boolean(suiteSearch) ||
    Boolean(categorySearch) ||
    Boolean(assigneeSearch) ||
    selectedEnvironments !== null ||
    selectedSuites !== null ||
    selectedCategories !== null ||
    selectedAssignees !== null;

  const updateExecution = (executionId, updates) => {
    setRun((currentRun) =>
      currentRun
        ? {
            ...currentRun,
            executions: currentRun.executions.map((execution) =>
              execution.id === executionId
                ? { ...execution, ...updates }
                : execution,
            ),
          }
        : currentRun,
    );
    setRunAnalyticsRetryKey((current) => current + 1);
  };

  const assignExecutionsToUser = async (
    executionIds,
    assignee = currentUser,
  ) => {
    if (!assignee?.id || executionActionBusy || executionIds.length === 0) {
      return;
    }
    const eligibleExecutionIds = [
      ...new Set(executionIds.filter((executionId) => {
        const execution = executions.find((item) => item.id === executionId);
        return (
          execution &&
          !run?.done_at &&
          !execution.started_at &&
          !execution.completed_at &&
          execution.valid
        );
      })),
    ];
    if (eligibleExecutionIds.length === 0) {
      return;
    }
    setExecutionActionBusy(true);
    setExecutionActionError('');
    try {
      const responses = await api.post('/executions/assign', {
        execution_ids: eligibleExecutionIds,
        assigned_to: assignee.id,
      });
      if (
        !Array.isArray(responses) ||
        responses.length !== eligibleExecutionIds.length
      ) {
        throw new Error('The API did not return every updated assignment.');
      }
      const assignmentUpdates = new Map(
        responses.map((response) => [
          response.id,
          {
            assigned_to: response.assigned_to,
            revision_number: response.revision_number,
            revision_created_by: response.revision_created_by,
            revision_created_by_email: currentUser?.email || null,
            revision_created_at: response.revision_created_at,
            assigned_to_first_name: assignee.first_name,
            assigned_to_last_name: assignee.last_name,
            assigned_to_email: assignee.email,
          },
        ]),
      );
      setRun((currentRun) =>
        currentRun
          ? {
              ...currentRun,
              executions: currentRun.executions.map((execution) => {
                const updates = assignmentUpdates.get(execution.id);
                return updates ? { ...execution, ...updates } : execution;
              }),
            }
          : currentRun,
      );
      setSelectedExecutionIds((current) => {
        const next = new Set(current);
        eligibleExecutionIds.forEach((id) => next.delete(id));
        return next;
      });
    } catch (requestError) {
      setExecutionActionError(
        requestError.message || 'Unable to assign executions.',
      );
    } finally {
      setExecutionActionBusy(false);
    }
  };

  const downloadSelectedExecutions = async () => {
    const executionIds = [...selectedExecutionIds];
    if (executionExportBusy || executionIds.length === 0) {
      return;
    }
    setExecutionExportBusy(true);
    setExecutionExportError('');
    try {
      const csvFile = await api.postBlob('/executions/export/csv', {
        execution_ids: executionIds,
      });
      const objectUrl = URL.createObjectURL(csvFile);
      const downloadLink = document.createElement('a');
      const safeRunName = (run?.name || 'run')
        .replace(/[^a-z0-9._-]+/gi, '_')
        .replace(/^_+|_+$/g, '');
      const now = new Date();
      const timestamp = [
        String(now.getFullYear()).slice(-2),
        String(now.getMonth() + 1).padStart(2, '0'),
        String(now.getDate()).padStart(2, '0'),
        String(now.getHours()).padStart(2, '0'),
        String(now.getMinutes()).padStart(2, '0'),
        String(now.getSeconds()).padStart(2, '0'),
      ].join('');
      downloadLink.href = objectUrl;
      downloadLink.download = `${safeRunName || 'run'}-executions-${timestamp}.csv`;
      downloadLink.style.display = 'none';
      document.body.append(downloadLink);
      downloadLink.click();
      downloadLink.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (requestError) {
      setExecutionExportError(
        requestError.message || 'Unable to export selected executions.',
      );
    } finally {
      setExecutionExportBusy(false);
    }
  };

  const bulkAssigneeLabel = (user) => {
    const name = [user.first_name, user.last_name].filter(Boolean).join(' ');
    const label = name || user.email || `USER ${user.id}`;
    return user.id === currentUser?.id
      ? `You (${label})${user.email && name ? ` · ${user.email}` : ''}`
      : `${label}${user.email && name ? ` · ${user.email}` : ''}`;
  };
  const bulkAssigneeOptions = assignmentUsers.filter((user) =>
    bulkAssigneeLabel(user)
      .toLocaleLowerCase()
      .includes(bulkAssigneeQuery.trim().toLocaleLowerCase()),
  );
  const selectedBulkAssignee = assignmentUsers.find(
    (user) => String(user.id) === bulkAssigneeId,
  );
  const assignableSelectedExecutionIds = [...selectedExecutionIds].filter(
    (executionId) => {
      const execution = executions.find((item) => item.id === executionId);
      return (
        execution &&
        !run?.done_at &&
        !execution.started_at &&
        !execution.completed_at &&
        execution.valid
      );
    },
  );
  const selectBulkAssignee = (user) => {
    setBulkAssigneeId(String(user.id));
    setBulkAssigneeQuery(bulkAssigneeLabel(user));
    setBulkAssigneeOpen(false);
    setBulkAssigneeActiveIndex(-1);
  };

  const toggleExecutionSelection = (executionId) => {
    setSelectedExecutionIds((current) => {
      const next = new Set(current);
      if (next.has(executionId)) {
        next.delete(executionId);
      } else {
        next.add(executionId);
      }
      return next;
    });
  };

  const setAllExecutionsSelected = (selected) => {
    setSelectedExecutionIds(
      selected ? new Set(executions.map((execution) => execution.id)) : new Set(),
    );
  };

  const startExecution = async (execution) => {
    if (executionActionBusy) {
      return;
    }
    setExecutionActionBusy(true);
    setExecutionActionError('');
    try {
      const responses = await api.post(
        `/executions/${execution.id}/start`,
        {},
      );
      if (!Array.isArray(responses) || responses.length === 0) {
        throw new Error('The API did not return the started execution.');
      }
      updateExecution(execution.id, {
        started_at: responses[0].started_at,
        started_by: responses[0].started_by,
        assigned_to: responses[0].assigned_to,
        running: responses[0].running,
        state: responses[0].state,
        revision_number: responses[0].revision_number,
        revision_created_by: responses[0].revision_created_by,
        revision_created_by_email: currentUser?.email || null,
        revision_created_at: responses[0].revision_created_at,
        assigned_to_first_name:
          execution.assigned_to === null
            ? currentUser?.first_name
            : execution.assigned_to_first_name,
        assigned_to_last_name:
          execution.assigned_to === null
            ? currentUser?.last_name
            : execution.assigned_to_last_name,
        assigned_to_email:
          execution.assigned_to === null
            ? currentUser?.email
            : execution.assigned_to_email,
      });
      setSelectedExecutionIds((current) => {
        const next = new Set(current);
        next.delete(execution.id);
        return next;
      });
      setSelectedExecutionId(execution.id);
    } catch (requestError) {
      setExecutionActionError(
        requestError.message || 'Unable to start execution.',
      );
    } finally {
      setExecutionActionBusy(false);
    }
  };

  const selectedExecution = executions.find(
    (execution) => execution.id === selectedExecutionId,
  );
  const assignedToMeFilterActive =
    Boolean(currentUser?.id) &&
    selectedAssignees?.length === 1 &&
    selectedAssignees[0] === String(currentUser.id);
  const completedExecutionCount = executions.filter(
    (execution) => execution.completed_at,
  ).length;
  const completionPercentage =
    executions.length > 0
      ? Math.round((completedExecutionCount / executions.length) * 100)
      : 0;
  const toggleCategoryAggregations = () => {
    const shouldOpen = !categoryAggregationsOpen;
    setCategoryAggregationsOpen(shouldOpen);
  };
  const copyHeaderScreenshot = async () => {
    const header = runHeaderContentRef.current;
    if (!header) {
      setHeaderScreenshotError('The execution header is not available.');
      return;
    }
    if (
      typeof navigator.clipboard?.write !== 'function' ||
      typeof ClipboardItem === 'undefined'
    ) {
      setHeaderScreenshotError(
        'This browser does not support copying images to the clipboard.',
      );
      return;
    }

    const screenshotStartedAt = Date.now();
    setHeaderScreenshotBusy(true);
    setHeaderScreenshotButtonFlash(true);
    setHeaderScreenshotCopied(false);
    setHeaderScreenshotError('');
    try {
      const canvas = await html2canvas(header, {
        backgroundColor: '#ffffff',
        scale: window.devicePixelRatio || 1,
        useCORS: true,
        ignoreElements: (element) =>
          element.matches(
            'button, .run-execution-breadcrumb-row, ' +
                '.run-execution-heading-actions, .run-execution-bulk-panel',
          ),
      });
      const image = await new Promise((resolve, reject) => {
        canvas.toBlob((blob) => {
          if (blob) {
            resolve(blob);
          } else {
            reject(new Error('The browser could not create a PNG image.'));
          }
        }, 'image/png');
      });
      await navigator.clipboard.write([
        new ClipboardItem({ 'image/png': image }),
      ]);
      const remainingButtonFlashTime =
        1000 - (Date.now() - screenshotStartedAt);
      if (remainingButtonFlashTime > 0) {
        await new Promise((resolve) =>
          window.setTimeout(resolve, remainingButtonFlashTime),
        );
      }
      setHeaderScreenshotCopied(true);
      setHeaderScreenshotFlashKey((current) => current + 1);
    } catch (screenshotError) {
      const message =
        screenshotError instanceof Error
          ? screenshotError.message
          : String(screenshotError);
      setHeaderScreenshotError(
        `Could not copy the header screenshot: ${message}`,
      );
    } finally {
      setHeaderScreenshotBusy(false);
    }
  };

  return (
    <main className="dashboard-container run-executions-page">
      <div className="run-execution-header-region" ref={runHeaderRef}>
        <div
          className="run-execution-header-slot"
          ref={runHeaderSlotRef}
        >
          <div
            className="run-execution-sticky-header"
            ref={runHeaderElementRef}
          >
            <div
              className="run-execution-header-expanded"
              ref={runHeaderContentRef}
            >
        <div className="run-execution-breadcrumb-row">
        <button
          className="project-form-back"
          type="button"
          onClick={() => navigate(`/projects/${run?.project_id || ''}`)}
        >
          <VscChevronLeft aria-hidden="true" />
          BACK
        </button>
        <nav className="run-execution-breadcrumbs" aria-label="Breadcrumb">
          <Link to="/projects">Projects</Link>
          <span aria-hidden="true">/</span>
          {run && (
            <Link to={`/projects/${run.project_id}`}>
              {project?.name || 'Project'}
            </Link>
          )}
          <span aria-hidden="true">/</span>
          {run && <Link to={`/projects/${run.project_id}`}>Runs</Link>}
          <span aria-hidden="true">/</span>
          <span aria-current="page">{run?.name || 'Run'}</span>
        </nav>
        </div>
        <header className="dashboard-heading">
        <div>
          <h2 className="run-execution-title">
            <span className="run-execution-dot-pair-primary">
              {run?.name || 'RUN EXECUTIONS'}
            </span>
            <span
              className="run-execution-dot-pair-separator"
              aria-hidden="true"
            >
              ·
            </span>
            <span className="run-execution-dot-pair-secondary">
              {project?.name || 'PROJECT'}
            </span>
          </h2>
          </div>
          <div className="run-execution-heading-actions">
            <div className="run-execution-copy-header-control">
              <button
                className={`run-execution-copy-header${
                  headerScreenshotButtonFlash ? ' is-capturing' : ''
                }`}
                type="button"
                aria-label={
                  headerScreenshotBusy
                    ? 'Creating header screenshot'
                    : 'Copy header screenshot to clipboard'
                }
                disabled={headerScreenshotBusy}
                onClick={copyHeaderScreenshot}
              >
                <VscDeviceCamera aria-hidden="true" />
                {headerScreenshotCopied && (
                  <span
                    className="run-execution-copy-header-success"
                    role="status"
                    aria-label="Copied to clipboard"
                  >
                    <VscCheck aria-hidden="true" />
                  </span>
                )}
              </button>
              {headerScreenshotError && (
                <span
                  className="run-execution-copy-header-error"
                  role="alert"
                >
                  {headerScreenshotError}
                </span>
              )}
            </div>
            <button
              className="run-execution-assignee-toggle"
              type="button"
              role="switch"
              aria-checked={assignedToMeFilterActive}
              aria-label="Show executions assigned to me"
              title={
                assignedToMeFilterActive
                  ? 'Showing executions assigned to you'
                  : 'Show only executions assigned to you'
              }
              disabled={!currentUser?.id}
              onClick={() =>
                setSelectedAssignees(
                  assignedToMeFilterActive
                    ? null
                    : [String(currentUser.id)],
                )
              }
            >
              <span className="run-execution-assignee-switch" aria-hidden="true">
                <span />
              </span>
              <span>ASSIGNED TO ME</span>
            </button>
          <div className="run-execution-preferences">
            <button
              className="run-execution-preferences-trigger"
              type="button"
              aria-label="Preferences"
              title="Preferences"
              aria-expanded={preferencesOpen}
              aria-controls="run-execution-preferences-panel"
              onClick={() => setPreferencesOpen((open) => !open)}
            >
              <VscGear aria-hidden="true" />
            </button>
          {preferencesOpen && (
            <section
              className="run-execution-preferences-panel"
              id="run-execution-preferences-panel"
              aria-label="Run execution preferences"
            >
              <button
                className="run-execution-preferences-option"
                type="button"
                disabled={!run}
                onClick={() => {
                  setPreferencesOpen(false);
                  if (run) {
                    navigate(
                      `/projects/${run.project_id}/runs/${run.id}/edit`,
                    );
                  }
                }}
              >
                ADD TEST CASES
              </button>
              <button
                className="run-execution-preferences-option"
                type="button"
                aria-expanded={environmentPreferencesOpen}
                onClick={() =>
                  setEnvironmentPreferencesOpen((open) => !open)
                }
              >
                ENVIRONMENT FIELDS
              </button>
              {environmentPreferencesOpen && (
                <div className="run-execution-preferences-fields">
                  <p>Choose which fields appear for each environment shape.</p>
                  {environmentShapeOptions.every(
                    (shape) => shape.fields.length === 0,
                  ) ? (
                    <p className="run-execution-preferences-empty">
                      No environment fields are available.
                    </p>
                  ) : (
                    environmentShapeOptions.map((shape) => {
                      const hiddenFields = new Set(
                        hiddenFieldsForShape(hiddenEnvironmentFields, shape.key),
                      );
                      return (
                        <fieldset
                          className="run-execution-preferences-shape"
                          key={shape.key}
                        >
                          <legend>{shape.label}</legend>
                          {shape.fields.length === 0 ? (
                            <p>No fields defined for this shape.</p>
                          ) : (
                            <div className="run-execution-preferences-options">
                              {shape.fields.map((field) => (
                                <label key={field}>
                                  <input
                                    type="checkbox"
                                    checked={!hiddenFields.has(field)}
                                    onChange={() =>
                                      setHiddenEnvironmentFields((current) => {
                                        const nextHiddenFields = new Set(
                                          current[shape.key] ??
                                            current['*'] ??
                                            [],
                                        );
                                        if (nextHiddenFields.has(field)) {
                                          nextHiddenFields.delete(field);
                                        } else {
                                          nextHiddenFields.add(field);
                                        }
                                        return {
                                          ...current,
                                          [shape.key]: [...nextHiddenFields],
                                        };
                                      })
                                    }
                                  />
                                  <span>{field}</span>
                                </label>
                              ))}
                            </div>
                          )}
                        </fieldset>
                      );
                    })
                  )}
                  <button
                    className="run-execution-preferences-reset"
                    type="button"
                    disabled={Object.keys(hiddenEnvironmentFields).length === 0}
                    onClick={() => setHiddenEnvironmentFields({})}
                  >
                    SHOW ALL FIELDS
                  </button>
                  {preferencesError && (
                    <p className="run-execution-preferences-error" role="alert">
                      {preferencesError}
                    </p>
                  )}
                </div>
              )}
            </section>
            )}
          </div>
          </div>
        </header>
        {!loading && run && !error && (
          <section
            className="run-execution-analytics"
            aria-label="Run execution summary"
          >
            <div className="run-execution-progress-card">
              <div className="run-progress-line">
                <span className="run-progress-label">RUN PROGRESS</span>
                <strong className="run-progress-count">
                  {completedExecutionCount}/{executions.length}
                </strong>
                <div
                  className="run-execution-progress-track"
                  role="progressbar"
                  aria-label="Run completion"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={completionPercentage}
                >
                  <span style={{ width: `${completionPercentage}%` }} />
                </div>
                <strong className="run-progress-percent">
                  {completionPercentage}%
                </strong>
              </div>
              {runAnalytics && (
                <div className="run-execution-timing-summary">
                  <span>
                    RUN SPAN:{' '}
                    <strong>
                      {formatExecutionDuration(runAnalytics.run_span_seconds)}
                    </strong>
                  </span>
                  <span>
                    TOTAL EFFORT:{' '}
                    <strong>
                      {formatExecutionDuration(runAnalytics.total_effort_seconds)}
                    </strong>
                  </span>
                  <span
                    className="run-execution-timing-info"
                    role="img"
                    title={`Timing coverage: ${runAnalytics.timing_coverage.usable_execution_count} of ${runAnalytics.timing_coverage.execution_count} executions. ${runAnalytics.timing_provisional ? 'Includes active work.' : ''}`}
                    aria-label={`Timing coverage: ${runAnalytics.timing_coverage.usable_execution_count} of ${runAnalytics.timing_coverage.execution_count} executions`}
                    tabIndex={0}
                  >
                    <VscInfo aria-hidden="true" />
                  </span>
                </div>
              )}
            </div>

            <div className="run-execution-category-card">
              <div className="run-execution-analytics-heading">
                <h3>Details</h3>
                <button
                  className="run-execution-category-toggle"
                  type="button"
                  aria-expanded={categoryAggregationsOpen}
                  aria-controls="run-execution-category-aggregations"
                  onClick={toggleCategoryAggregations}
                >
                  {categoryAggregationsOpen ? (
                    <VscChevronDown aria-hidden="true" />
                  ) : (
                    <VscChevronRight aria-hidden="true" />
                  )}
                  {categoryAggregationsOpen ? 'HIDE' : 'SHOW'}
                </button>
              </div>
              {categoryAggregationsOpen && (
                <div id="run-execution-category-aggregations">
                  <h4 className="run-execution-analytics-subheading">
                    BY CATEGORY
                  </h4>
                  {runAnalyticsLoading && !runAnalytics && (
                    <p className="run-execution-analytics-message">
                      LOADING CATEGORY AGGREGATIONS
                    </p>
                  )}
                  {runAnalyticsError && (
                    <div className="run-execution-analytics-error" role="alert">
                      <span>{runAnalyticsError}</span>
                      <button
                        type="button"
                        onClick={() =>
                          setRunAnalyticsRetryKey((current) => current + 1)
                        }
                      >
                        RETRY
                      </button>
                    </div>
                  )}
                  {runAnalytics && runAnalytics.categories.length > 0 && (
                    <div
                      className="run-execution-category-list"
                      role="list"
                      aria-label="Category progress details"
                    >
                      {runAnalytics.categories.map((category) => (
                        <article
                          className="run-execution-category-summary"
                          role="listitem"
                          key={`${category.test_suite_id}-${category.category_id}`}
                        >
                          <div className="run-category-identity">
                            <strong
                              title={`${category.category_name} · ${category.test_suite_name}`}
                            >
                              <span className="run-execution-dot-pair-primary">
                                {category.category_name}
                              </span>
                              <small aria-hidden="true">·</small>
                              <span className="run-execution-dot-pair-secondary">
                                {category.test_suite_name}
                              </span>
                            </strong>
                          </div>
                          <span className="run-category-completion-count">
                            {category.done_execution_count}/
                            {category.all_execution_count}
                          </span>
                          <ExecutionStatusDistribution
                            aggregate={category}
                            label={`category ${category.category_name}, suite ${category.test_suite_name}`}
                          />
                        </article>
                      ))}
                    </div>
                  )}
                  {!runAnalyticsLoading &&
                    !runAnalyticsError &&
                    runAnalytics?.categories.length === 0 && (
                      <p className="run-execution-analytics-message">
                        No categorized executions in this run.
                      </p>
                    )}

                  <h4 className="run-execution-analytics-subheading">
                    BY ENVIRONMENT
                  </h4>
                  {runEnvironmentAnalyticsLoading &&
                    !runEnvironmentAnalytics && (
                      <p className="run-execution-analytics-message">
                        LOADING ENVIRONMENT AGGREGATIONS
                      </p>
                    )}
                  {runEnvironmentAnalyticsError && (
                    <div className="run-execution-analytics-error" role="alert">
                      <span>{runEnvironmentAnalyticsError}</span>
                      <button
                        type="button"
                        onClick={() =>
                          setRunAnalyticsRetryKey((current) => current + 1)
                        }
                      >
                        RETRY
                      </button>
                    </div>
                  )}
                  {runEnvironmentAnalytics &&
                    runEnvironmentAnalytics.environments.length > 0 && (
                      <div className="run-execution-environment-tables">
                        {environmentAggregateGroups.map((group) => (
                          <section
                            className="run-execution-environment-group"
                            aria-label={group.label}
                            key={group.key}
                          >
                            <h5>{group.label}</h5>
                            <div className="run-execution-environment-table-scroll">
                              <table className="run-execution-environment-table">
                                <thead>
                                  <tr>
                                    {group.fields.map((field) => (
                                      <th
                                        className="run-environment-value-column"
                                        scope="col"
                                        key={field}
                                      >
                                        {field}
                                      </th>
                                    ))}
                                    {group.fields.length === 0 && (
                                      <th scope="col">ENVIRONMENT</th>
                                    )}
                                    <th scope="col">DONE</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {group.environments.map((environment) => {
                                    const donePercentage =
                                      environment.all_execution_count > 0
                                        ? Math.round(
                                            (environment.done_execution_count /
                                              environment.all_execution_count) *
                                              100,
                                          )
                                        : 0;
                                    return (
                                      <tr
                                        key={`${environment.environment_shape_id}-${JSON.stringify(
                                          stableValue(environment.environment),
                                        )}`}
                                      >
                                        {group.fields.length > 0 ? (
                                          group.fields.map((field) => (
                                            <td
                                              className="run-environment-value-column"
                                              key={field}
                                              title={
                                                environment.environment?.[field] ===
                                                undefined
                                                  ? ''
                                                  : formatEnvironmentValue(
                                                      environment.environment[field],
                                                    )
                                              }
                                            >
                                              {environment.environment?.[field] ===
                                              undefined
                                                ? '—'
                                                : formatEnvironmentValue(
                                                    environment.environment[field],
                                                  )}
                                            </td>
                                          ))
                                        ) : (
                                          <td>
                                            {environmentLabel(
                                              environment.environment,
                                              new Set(
                                                hiddenFieldsForShape(
                                                  hiddenEnvironmentFields,
                                                  group.key,
                                                ),
                                              ),
                                            )}
                                          </td>
                                        )}
                                        <td>
                                          <div
                                            className="run-execution-environment-done-track"
                                            role="progressbar"
                                            aria-label={`${environment.done_execution_count} of ${environment.all_execution_count} executions done`}
                                            aria-valuemin={0}
                                            aria-valuemax={100}
                                            aria-valuenow={donePercentage}
                                            title={`${environment.done_execution_count}/${environment.all_execution_count} done`}
                                          >
                                            <span
                                              style={{
                                                width: `${donePercentage}%`,
                                              }}
                                            />
                                            <strong>{donePercentage}%</strong>
                                          </div>
                                        </td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                          </section>
                        ))}
                      </div>
                    )}
                  {!runEnvironmentAnalyticsLoading &&
                    !runEnvironmentAnalyticsError &&
                    runEnvironmentAnalytics?.environments.length === 0 && (
                      <p className="run-execution-analytics-message">
                        No environments in this run.
                      </p>
                    )}
                </div>
              )}
            </div>
          </section>
        )}
            </div>
          </div>
        </div>
        <div
          className="run-execution-compact-header"
          ref={runCompactHeaderRef}
          aria-hidden={loading || !run || Boolean(error)}
        >
          {!loading && run && !error && (
            <>
            <button
              className="run-execution-compact-back"
              type="button"
              aria-label="Back to project runs"
              title="Back to project runs"
              onClick={() => navigate(`/projects/${run.project_id}`)}
            >
              <VscChevronLeft aria-hidden="true" />
            </button>
            <div className="run-execution-condensed-title">
              <strong title={run.name}>{run.name}</strong>
              <small title={project?.name || 'PROJECT'}>
                {project?.name || 'PROJECT'}
              </small>
            </div>
            <div className="run-execution-condensed-progress">
              <span>
                {completedExecutionCount}/{executions.length}
              </span>
              <div
                className="run-execution-progress-track"
                role="progressbar"
                aria-label="Run completion"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={completionPercentage}
              >
                <span style={{ width: `${completionPercentage}%` }} />
              </div>
              <strong>{completionPercentage}%</strong>
            </div>
            <button
              className="run-execution-compact-action"
              type="button"
              aria-expanded={categoryAggregationsOpen}
              aria-controls="run-execution-category-aggregations"
              aria-label={
                categoryAggregationsOpen ? 'Hide details' : 'Show details'
              }
              title={categoryAggregationsOpen ? 'Hide details' : 'Show details'}
              onClick={toggleCategoryAggregations}
            >
              {categoryAggregationsOpen ? (
                <VscChevronDown aria-hidden="true" />
              ) : (
                <VscChevronRight aria-hidden="true" />
              )}
            </button>
            <button
              className="run-execution-compact-action"
              type="button"
              aria-label="Run settings"
              title="Run settings"
              aria-expanded={preferencesOpen}
              aria-controls="run-execution-preferences-panel"
              onClick={() => setPreferencesOpen((open) => !open)}
            >
              <VscGear aria-hidden="true" />
            </button>
            </>
          )}
        </div>
      </div>

      {!loading && run && !error && (
        <details
          className="run-execution-bulk-panel"
          open={bulkActionsOpen}
          onToggle={(event) => {
            const isOpen = event.currentTarget.open;
            setBulkActionsOpen(isOpen);
            if (!isOpen) {
              setBulkAssigneeOpen(false);
              setBulkAssigneeActiveIndex(-1);
              if (selectedBulkAssignee) {
                setBulkAssigneeQuery(
                  bulkAssigneeLabel(selectedBulkAssignee),
                );
              }
            }
          }}
        >
          <summary className="run-execution-bulk-summary">
            <span>Selected executions</span>
            <span className="run-execution-bulk-selection-count">
              {selectedExecutionIds.size} execution
              {selectedExecutionIds.size === 1 ? '' : 's'} selected
            </span>
          </summary>
          <div className="run-execution-bulk-content">
            <section
              className="run-execution-bulk-section"
              aria-labelledby="run-execution-bulk-assignment-title"
            >
              <h3 id="run-execution-bulk-assignment-title">Assignment</h3>
              <p>Assign eligible selected executions to a project member.</p>
              <div className="run-execution-bulk-assignment-controls">
                <div
                  className="run-execution-bulk-assignee"
                  onBlur={(event) => {
                    if (!event.currentTarget.contains(event.relatedTarget)) {
                      setBulkAssigneeOpen(false);
                      setBulkAssigneeActiveIndex(-1);
                      if (selectedBulkAssignee) {
                        setBulkAssigneeQuery(
                          bulkAssigneeLabel(selectedBulkAssignee),
                        );
                      }
                    }
                  }}
                >
                  <input
                    id="run-execution-bulk-assignee"
                    role="combobox"
                    aria-haspopup="listbox"
                    aria-label="Search project members to assign executions"
                    aria-autocomplete="list"
                    aria-expanded={bulkAssigneeOpen}
                    aria-controls="run-execution-bulk-assignee-options"
                    aria-activedescendant={
                      bulkAssigneeOpen && bulkAssigneeActiveIndex >= 0
                        ? `run-execution-bulk-assignee-option-${bulkAssigneeActiveIndex}`
                        : undefined
                    }
                    autoComplete="off"
                    disabled={
                      assignmentUsersLoading || assignmentUsers.length === 0
                    }
                    placeholder={
                      assignmentUsersLoading
                        ? 'Loading project members…'
                        : 'Search project members'
                    }
                    value={
                      bulkAssigneeOpen
                        ? bulkAssigneeQuery
                        : selectedBulkAssignee
                          ? bulkAssigneeLabel(selectedBulkAssignee)
                          : bulkAssigneeQuery
                    }
                    onFocus={() => {
                      if (bulkAssigneeId) {
                        setBulkAssigneeQuery('');
                      }
                      setBulkAssigneeOpen(true);
                      setBulkAssigneeActiveIndex(-1);
                    }}
                    onClick={() => setBulkAssigneeOpen(true)}
                    onChange={(event) => {
                      setBulkAssigneeQuery(event.target.value);
                      setBulkAssigneeId('');
                      setBulkAssigneeOpen(true);
                      setBulkAssigneeActiveIndex(-1);
                    }}
                    onKeyDown={(event) => {
                      if (
                        event.key === 'ArrowDown' ||
                        event.key === 'ArrowUp'
                      ) {
                        event.preventDefault();
                        setBulkAssigneeOpen(true);
                        setBulkAssigneeActiveIndex((current) => {
                          if (bulkAssigneeOptions.length === 0) return -1;
                          if (current < 0) {
                            return event.key === 'ArrowDown'
                              ? 0
                              : bulkAssigneeOptions.length - 1;
                          }
                          const direction = event.key === 'ArrowDown' ? 1 : -1;
                          return (
                            current +
                            direction +
                            bulkAssigneeOptions.length
                          ) % bulkAssigneeOptions.length;
                        });
                      } else if (
                        event.key === 'Enter' &&
                        bulkAssigneeOpen &&
                        bulkAssigneeActiveIndex >= 0
                      ) {
                        event.preventDefault();
                        const user =
                          bulkAssigneeOptions[bulkAssigneeActiveIndex];
                        if (user) {
                          selectBulkAssignee(user);
                        }
                      } else if (
                        event.key === 'Escape' &&
                        bulkAssigneeOpen
                      ) {
                        event.preventDefault();
                        setBulkAssigneeOpen(false);
                        setBulkAssigneeActiveIndex(-1);
                        if (selectedBulkAssignee) {
                          setBulkAssigneeQuery(
                            bulkAssigneeLabel(selectedBulkAssignee),
                          );
                        }
                      }
                    }}
                  />
                  <div
                    className="run-execution-bulk-assignee-options"
                    id="run-execution-bulk-assignee-options"
                    role="listbox"
                    hidden={!bulkAssigneeOpen}
                  >
                    {bulkAssigneeOptions.length > 0 ? (
                      bulkAssigneeOptions.map((user, index) => (
                        <div
                          key={user.id}
                          id={`run-execution-bulk-assignee-option-${index}`}
                          className={
                            index === bulkAssigneeActiveIndex
                              ? 'run-execution-bulk-assignee-option is-active'
                              : 'run-execution-bulk-assignee-option'
                          }
                          role="option"
                          aria-selected={String(user.id) === bulkAssigneeId}
                          onMouseDown={(event) => event.preventDefault()}
                          onClick={() => selectBulkAssignee(user)}
                        >
                          {bulkAssigneeLabel(user)}
                        </div>
                      ))
                    ) : (
                      <div className="run-execution-bulk-assignee-empty">
                        No matching project members.
                      </div>
                    )}
                  </div>
                </div>
                <button
                  className="technical-button run-execution-bulk-action"
                  type="button"
                  disabled={
                    assignableSelectedExecutionIds.length === 0 ||
                    !selectedBulkAssignee ||
                    assignmentUsersLoading ||
                    executionActionBusy
                  }
                  onClick={() =>
                    assignExecutionsToUser(
                      [...selectedExecutionIds],
                      selectedBulkAssignee,
                    )
                  }
                >
                  {executionActionBusy ? 'ASSIGNING…' : 'ASSIGN'}
                </button>
              </div>
              {assignmentUsersError && (
                <p className="run-execution-bulk-error" role="alert">
                  {assignmentUsersError}
                </p>
              )}
              {!assignmentUsersLoading &&
                !assignmentUsersError &&
                assignmentUsers.length === 0 && (
                  <p className="run-execution-bulk-note">
                    No project members are available for assignment.
                  </p>
                )}
            </section>
            <section
              className="run-execution-bulk-section run-execution-bulk-export"
              aria-labelledby="run-execution-bulk-export-title"
            >
              <h3 id="run-execution-bulk-export-title">CSV export</h3>
              <p>
                Download selected test-case details and execution data in one
                CSV.
              </p>
              <button
                className="technical-button technical-button-secondary run-execution-bulk-action"
                type="button"
                disabled={
                  selectedExecutionIds.size === 0 || executionExportBusy
                }
                onClick={downloadSelectedExecutions}
              >
                {executionExportBusy ? 'PREPARING CSV…' : 'DOWNLOAD CSV'}
              </button>
              {executionExportError && (
                <p className="run-execution-bulk-error" role="alert">
                  {executionExportError}
                </p>
              )}
            </section>
          </div>
        </details>
      )}

      {!loading && run && !error && (
        <div className="run-execution-selection-toolbar">
          <label className="run-execution-select-all">
            <input
              type="checkbox"
              aria-label="Select all executions"
              checked={allExecutionsSelected}
              ref={(checkbox) => {
                if (checkbox) {
                  checkbox.indeterminate = someExecutionsSelected;
                }
              }}
              onChange={(event) =>
                setAllExecutionsSelected(event.target.checked)
              }
            />
            <span>Select all executions</span>
          </label>
          <span className="run-execution-bulk-selection-count">
            {selectedExecutionIds.size} of {executions.length} selected
          </span>
        </div>
      )}

      {loading && <p className="table-message">LOADING EXECUTIONS...</p>}
      {error && (
        <div className="table-message error-message" role="alert">
          <span>{error}</span>
          {!loading && (
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => setRetryKey((current) => current + 1)}
            >
              RETRY
            </button>
          )}
        </div>
      )}
      {headerScreenshotFlashKey > 0 && (
        <div
          key={headerScreenshotFlashKey}
          className="run-execution-camera-flash"
          aria-hidden="true"
          onAnimationEnd={() => setHeaderScreenshotFlashKey(0)}
        />
      )}
      {!loading && run && !error && (
        <>
          <div
            className={`run-execution-filter-shell${filtersOpen ? ' is-open' : ''}`}
          >
            <button
              className="run-execution-pane-toggle"
              type="button"
              aria-label={filtersOpen ? 'Hide filters pane' : 'Show filters pane'}
              title={filtersOpen ? 'Hide filters pane' : 'Show filters pane'}
              aria-expanded={filtersOpen}
              aria-controls="run-execution-filter-pane"
              onClick={() => setFiltersOpen((open) => !open)}
            >
              {filtersOpen ? (
                <VscLayoutSidebarRightOff aria-hidden="true" />
              ) : (
                <VscLayoutSidebarRight aria-hidden="true" />
              )}
            </button>
            <aside
              className="run-execution-filter-pane"
              id="run-execution-filter-pane"
              aria-label="Execution filters"
            >
              <div className="run-execution-filter-pane-heading">
                <h3>FILTERS</h3>
                <div className="run-execution-filter-pane-actions">
                  <button
                    className="run-execution-clear-filters"
                    type="button"
                    title="Clear all filters"
                    aria-label="Clear all filters"
                    disabled={!hasActiveFilters}
                    onClick={clearFilters}
                  >
                    <VscClearAll aria-hidden="true" />
                  </button>
                  <button
                    className="run-execution-clear-filters"
                    type="button"
                    title="Hide filters pane"
                    aria-label="Hide filters pane"
                    onClick={() => setFiltersOpen(false)}
                  >
                    <VscClose aria-hidden="true" />
                  </button>
                </div>
              </div>
              <ExecutionSlicer
                label="ASSIGNEES"
                options={assigneeOptions}
                selectedValues={selectedAssignees}
                onChange={setSelectedAssignees}
                search={assigneeSearch}
                onSearchChange={setAssigneeSearch}
                searchResult={assigneeRegex}
              />
              <ExecutionSlicer
                label="ENVIRONMENTS"
                options={environmentOptions}
                selectedValues={selectedEnvironments}
                onChange={setSelectedEnvironments}
                search={environmentSearch}
                onSearchChange={setEnvironmentSearch}
                searchResult={environmentRegex}
                matches={(option, expression) =>
                  option.environment === undefined
                    ? expression.test(option.label)
                    : environmentSearchMatches(option.environment, expression)
                }
              />
              <ExecutionSlicer
                label="TEST SUITES"
                options={suiteOptions}
                selectedValues={selectedSuites}
                onChange={setSelectedSuites}
                search={suiteSearch}
                onSearchChange={setSuiteSearch}
                searchResult={suiteRegex}
              />
              <ExecutionSlicer
                label="CATEGORIES"
                options={categoryOptions}
                selectedValues={selectedCategories}
                onChange={setSelectedCategories}
                search={categorySearch}
                onSearchChange={setCategorySearch}
                searchResult={categoryRegex}
              />
              <ExecutionRegexFilter
                label="TEST CASES"
                value={testCaseSearch}
                onChange={setTestCaseSearch}
                result={testCaseRegex}
              />
            </aside>
          </div>
          {executionActionError && (
            <p className="table-message error-message" role="alert">
              {executionActionError}
            </p>
          )}

          {executions.length === 0 ? (
            <p className="table-message">THIS RUN HAS NO EXECUTIONS</p>
          ) : visibleEnvironmentGroups.length === 0 ? (
            <p className="table-message">NO EXECUTIONS MATCH THE SELECTED FILTERS</p>
          ) : (
            <div className="run-execution-environments">
              {visibleEnvironmentGroups.map((group, index) => (
                <Fragment key={group.key}>
                  {(index === 0 ||
                    visibleEnvironmentGroups[index - 1].shapeKey !==
                      group.shapeKey) && (
                    <div className="run-execution-shape-divider">
                      <span>{group.shapeLabel}</span>
                    </div>
                  )}
                  <section className="run-execution-environment">
                  <button
                    className="run-execution-environment-heading"
                    type="button"
                    aria-expanded={expandedEnvironments.has(group.key)}
                    onClick={() =>
                      toggleSetValue(setExpandedEnvironments, group.key)
                    }
                  >
                    {expandedEnvironments.has(group.key) ? (
                      <VscChevronDown aria-hidden="true" />
                    ) : (
                      <VscChevronRight aria-hidden="true" />
                    )}
                    <span className="run-execution-environment-fields">
                      {group.fields.length > 0
                        ? group.fields.map(([name, value]) => (
                            <span key={name}>
                              <b>{name}:</b> {formatEnvironmentValue(value)}
                            </span>
                          ))
                        : <span>{group.label}</span>}
                    </span>
                    <small>
                      {group.categories.reduce(
                        (total, category) =>
                          total + category.executions.length,
                        0,
                      )}{' '}
                      EXECUTIONS
                    </small>
                  </button>
                  {expandedEnvironments.has(group.key) && (
                    <div className="run-execution-environment-content">
                      {group.categories.map((category) => (
                        <section
                          className="run-execution-category"
                          key={category.name}
                        >
                          <header className="run-execution-category-heading">
                            <h3>{category.name}</h3>
                            <span>
                              {category.executions.length}{' '}
                              {category.executions.length === 1
                                ? 'TEST CASE'
                                : 'TEST CASES'}
                            </span>
                          </header>
                          <div className="run-execution-table-wrap">
                            <table className="run-execution-table">
                              <thead>
                                <tr>
                                  <th scope="col">SELECT</th>
                                  <th scope="col">TEST CASE</th>
                                  <th scope="col">TEST SUITE</th>
                                  <th scope="col">ASSIGNED TO</th>
                                  <th scope="col">ACTIONS</th>
                                </tr>
                              </thead>
                              <tbody>
                                {category.executions.map((execution) => {
                                  const version = execution.test_case_version;
                                  const caseName =
                                    version?.name ||
                                    `TEST CASE VERSION ${execution.test_case_version_id}`;
                                  const canAssign =
                                    Boolean(currentUser?.id) &&
                                    !run.done_at &&
                                    !execution.started_at &&
                                    execution.valid;
                                  const assignedToMe =
                                    Boolean(currentUser?.id) &&
                                    execution.assigned_to === currentUser.id;
                                  const canStart =
                                    Boolean(run.started_at) &&
                                    !run.done_at &&
                                    execution.valid &&
                                    !execution.started_at &&
                                    assignedToMe;
                                  return (
                                    <tr
                                      key={execution.id}
                                      onDoubleClick={(event) => {
                                        if (
                                          event.target instanceof Element &&
                                          event.target.closest(
                                            'button, input, select, a, textarea, label',
                                          )
                                        ) {
                                          return;
                                        }
                                        setSelectedExecutionId(execution.id);
                                      }}
                                    >
                                      <td>
                                        <input
                                          type="checkbox"
                                          aria-label={`Select ${caseName} for bulk actions`}
                                          checked={selectedExecutionIds.has(execution.id)}
                                          onChange={() =>
                                            toggleExecutionSelection(execution.id)
                                          }
                                        />
                                      </td>
                                      <th scope="row">
                                        <button
                                          className="run-execution-case-link"
                                          type="button"
                                          onClick={() =>
                                            setSelectedExecutionId(execution.id)
                                          }
                                        >
                                          {caseName}
                                        </button>
                                      </th>
                                      <td>
                                        {execution.test_suite_name ||
                                          version?.test_suite_name ||
                                          'UNKNOWN SUITE'}
                                      </td>
                                      <td>
                                        <span
                                          className="run-execution-assignee-label"
                                          title={assigneeLabel(execution)}
                                        >
                                          {assigneeLabel(execution)}
                                        </span>
                                      </td>
                                      <td>
                                        <div className="project-run-actions">
                                          {execution.completed_at ? (
                                            <span className="run-execution-running">
                                              COMPLETED
                                            </span>
                                          ) : !execution.valid ? (
                                            <span className="run-execution-running">
                                              INVALIDATED
                                            </span>
                                          ) : execution.started_at ? (
                                              <span
                                                className="run-execution-running"
                                                title={execution.state || (execution.running ? 'Running' : 'Stopped')}
                                              >
                                                <span>{execution.running ? 'RUNNING' : 'STOPPED'}</span>
                                                <span className="run-execution-state-label">
                                                  {execution.state || 'STATE UNKNOWN'}
                                                </span>
                                              </span>
                                          ) : !run.done_at && (
                                            assignedToMe ? (
                                              <button
                                                className="technical-button run-execution-row-action"
                                                type="button"
                                                aria-label={`Start execution ${execution.id}`}
                                                title={
                                                  canStart
                                                    ? 'Start execution and open the execution wizard'
                                                    : 'Start the run before starting this execution'
                                                }
                                                disabled={!canStart || executionActionBusy}
                                                onClick={() => startExecution(execution)}
                                              >
                                                <VscDebugStart aria-hidden="true" />
                                                START
                                              </button>
                                            ) : (
                                              <button
                                                className="technical-button technical-button-secondary run-execution-row-action"
                                                type="button"
                                                aria-label={`Assign execution ${execution.id} to me`}
                                                title="Assign this execution to me"
                                                disabled={!canAssign || executionActionBusy}
                                                onClick={() =>
                                                  assignExecutionsToUser([execution.id])
                                                }
                                              >
                                                <VscAccount aria-hidden="true" />
                                                ASSIGN TO ME
                                              </button>
                                            )
                                          )}
                                        </div>
                                      </td>
                                    </tr>
                                  );
                                })}
                              </tbody>
                            </table>
                          </div>
                        </section>
                      ))}
                    </div>
                  )}
                  </section>
                </Fragment>
              ))}
            </div>
          )}
        </>
      )}
      {selectedExecution && (
        <ExecutionDetailsDialog
          key={selectedExecution.id}
          run={run}
          execution={selectedExecution}
          currentUser={currentUser}
          onClose={() => setSelectedExecutionId(null)}
          onExecutionUpdated={updateExecution}
        />
      )}
    </main>
  );
}

export default RunExecutionsPage;
