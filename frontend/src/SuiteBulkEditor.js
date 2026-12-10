import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { VscAdd, VscChevronDown, VscClose, VscEllipsis } from 'react-icons/vsc';
import { api } from './api/client';

const PAGE_SIZE = 500;
const TEST_CASE_CREATE_BATCH_SIZE = 25;

export function parseClipboardTable(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;

  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (character === '"') {
      if (quoted && text[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else if (quoted || cell.length === 0) {
        quoted = !quoted;
      } else {
        cell += character;
      }
    } else if (!quoted && character === '\t') {
      row.push(cell);
      cell = '';
    } else if (!quoted && (character === '\n' || character === '\r')) {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = '';
      if (character === '\r' && text[index + 1] === '\n') {
        index += 1;
      }
    } else {
      cell += character;
    }
  }
  if (cell.length || row.length) {
    row.push(cell);
    rows.push(row);
  }
  return rows;
}

function allocateRowId(nextId) {
  const id = nextId.current;
  nextId.current += 1;
  return id;
}

async function loadPages(path) {
  const rows = [];
  let offset = 0;
  let page;
  do {
    page = await api.post(path, {
      queries: [{}],
      offset,
      limit: PAGE_SIZE,
    });
    rows.push(...page);
    offset += page.length;
  } while (page.length === PAGE_SIZE);
  return rows;
}

function nextPastedRows(text, columns, startRow, startColumn, currentRows, getNextId) {
  const pasted = parseClipboardTable(text);
  const rows = [...currentRows];
  const changedCells = [];

  pasted.forEach((values, rowOffset) => {
    const rowIndex = startRow + rowOffset;
    while (rows.length <= rowIndex) {
      rows.push({ id: getNextId(), ...Object.fromEntries(columns.map((key) => [key, ''])) });
    }
    values.forEach((value, columnOffset) => {
      const key = columns[startColumn + columnOffset];
      if (key) {
        rows[rowIndex] = { ...rows[rowIndex], [key]: value };
        changedCells.push({ rowId: rows[rowIndex].id, key });
      }
    });
  });
  return { rows, changedCells };
}

function CategoryRowsTable({ rows, setRows, categories, nextId, disabled }) {
  const update = (index, name) =>
    setRows((current) =>
      current.map((row, rowIndex) =>
        rowIndex === index ? { ...row, name } : row,
      ),
    );

  const paste = (event, index) => {
    const value = event.clipboardData?.getData('text');
    if (!value || (!value.includes('\t') && !value.includes('\n'))) {
      return;
    }
    event.preventDefault();
    const pastedNames = parseClipboardTable(value)
      .map((cells) => cells[0] || '')
      .filter((name) => name.trim());
    const next = [...rows];
    pastedNames.forEach((name, offset) => {
      const rowIndex = index + offset;
      if (rowIndex < next.length) {
        next[rowIndex] = { ...next[rowIndex], name };
      } else {
        next.push({ id: allocateRowId(nextId), name });
      }
    });
    setRows(next);
  };

  const remove = (id) =>
    setRows((current) => current.filter((row) => row.id !== id));
  const existingNames = new Set(
    categories.map((category) => category.name.toLocaleLowerCase()),
  );
  const rowNameCounts = new Map();
  rows.forEach((row) => {
    const normalizedName = row.name.trim().toLocaleLowerCase();
    if (normalizedName) {
      rowNameCounts.set(normalizedName, (rowNameCounts.get(normalizedName) || 0) + 1);
    }
  });

  return (
    <div className="suite-bulk-table-wrap">
      <table className="suite-bulk-table category-bulk-table">
        <thead>
          <tr><th scope="col">Category name</th><th scope="col">Action</th></tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const normalizedName = row.name.trim().toLocaleLowerCase();
            const alreadyExists = existingNames.has(normalizedName);
            const duplicate = alreadyExists || rowNameCounts.get(normalizedName) > 1;
            return (
              <tr key={row.id}>
                <td>
                  <input
                    aria-label={`Category ${index + 1}`}
                    aria-invalid={Boolean(row.name.trim() && duplicate)}
                    className={row.name.trim() && duplicate ? 'suite-bulk-invalid' : ''}
                    value={row.name}
                    disabled={disabled}
                    onChange={(event) => update(index, event.target.value)}
                    onPaste={(event) => paste(event, index)}
                  />
                  {row.name.trim() && duplicate && (
                    <small className="suite-bulk-error">
                      {alreadyExists ? 'Already exists in this suite' : 'Repeated in this table'}
                    </small>
                  )}
                </td>
                <td>
                  <button
                    className="suite-bulk-remove"
                    type="button"
                    disabled={disabled}
                    aria-label={`Remove category row ${index + 1}`}
                    onClick={() => remove(row.id)}
                  >
                    <VscClose aria-hidden="true" />
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function CategoryBulkDialog({
  suite,
  categories,
  initialNames = [],
  onClose,
  onCreated,
}) {
  const [rows, setRows] = useState(() => {
    const names = initialNames.length > 0 ? initialNames : [''];
    return names.map((name, index) => ({ id: index + 1, name }));
  });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const nextId = useRef(rows.length + 1);

  const save = async () => {
    const names = rows.map((row) => row.name.trim()).filter(Boolean);
    if (names.length === 0) {
      setError('Enter at least one category name.');
      return;
    }
    const existingNames = new Set(
      categories.map((category) => category.name.toLocaleLowerCase()),
    );
    const nameCounts = new Map();
    names.forEach((name) => {
      const normalizedName = name.toLocaleLowerCase();
      nameCounts.set(normalizedName, (nameCounts.get(normalizedName) || 0) + 1);
    });
    const hasExistingName = names.some((name) =>
      existingNames.has(name.toLocaleLowerCase()),
    );
    const hasRepeatedName = [...nameCounts.values()].some((count) => count > 1);
    if (hasExistingName || hasRepeatedName) {
      setError('Remove existing or repeated category names before saving.');
      return;
    }

    setSaving(true);
    setError('');
    try {
      const created = await api.post(
        '/categories',
        names.map((name) => ({ test_suite_id: suite.id, name })),
      );
      if (created.length !== names.length || created.some((item) => !item.id)) {
        throw new Error('The API did not return every created category.');
      }
      onCreated(created);
      onClose();
    } catch (requestError) {
      setError(requestError.message || 'Unable to create categories.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="catalog-dialog-backdrop suite-bulk-backdrop">
      <section
        className="catalog-dialog suite-bulk-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="category-bulk-title"
      >
        <header className="catalog-dialog-header">
          <div>
            <p className="eyebrow">{suite.name} / CATEGORIES</p>
            <h2 id="category-bulk-title">Add categories</h2>
            <p>Paste a single Excel column into a category name cell.</p>
          </div>
          <button className="catalog-dialog-close" type="button" aria-label="Close categories" disabled={saving} onClick={onClose}>
            <VscClose aria-hidden="true" />
          </button>
        </header>
        {categories.length > 0 && (
          <div className="suite-existing-categories">
            <strong>Already in this suite</strong>
            <div className="suite-bulk-table-wrap">
              <table className="suite-bulk-table category-bulk-table">
                <thead>
                  <tr><th scope="col">Category name</th><th scope="col">State</th></tr>
                </thead>
                <tbody>
                  {categories.map((category) => (
                    <tr key={category.id}>
                      <td><input aria-label={`Existing category ${category.name}`} value={category.name} readOnly /></td>
                      <td className="suite-existing-category-state">EXISTS</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        <CategoryRowsTable
          rows={rows}
          setRows={setRows}
          categories={categories}
          nextId={nextId}
          disabled={saving}
        />
        {error && <p className="suite-bulk-form-error" role="alert">{error}</p>}
        <footer className="case-dialog-actions">
          <button
            className="technical-button technical-button-secondary"
            type="button"
            disabled={saving}
            onClick={() => {
              const id = allocateRowId(nextId);
              setRows((current) => [...current, { id, name: '' }]);
            }}
          >
            <VscAdd aria-hidden="true" /> ADD ROW
          </button>
          <span className="suite-bulk-footer-spacer" />
          <button className="technical-button technical-button-secondary" type="button" disabled={saving} onClick={onClose}>CANCEL</button>
          <button className="technical-button" type="button" disabled={saving} onClick={save}>
            {saving ? 'SAVING...' : `ADD ${rows.filter((row) => row.name.trim()).length} CATEGORIES`}
          </button>
        </footer>
      </section>
    </div>
  );
}

export function SuiteComboBox({
  label,
  value,
  options,
  disabled,
  invalid,
  placeholder,
  onChange,
  onPaste,
}) {
  const id = useId();
  const wrapperRef = useRef(null);
  const inputRef = useRef(null);
  const popupRef = useRef(null);
  const [open, setOpen] = useState(false);
  const [showAllOptions, setShowAllOptions] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [popupStyle, setPopupStyle] = useState({});
  const filteredOptions = showAllOptions
    ? options
    : options.filter((option) =>
        option.label.toLocaleLowerCase().includes(value.toLocaleLowerCase()),
      );

  useEffect(() => {
    if (!open) return undefined;

    const updatePopupPosition = () => {
      const bounds = inputRef.current?.getBoundingClientRect();
      if (!bounds) return;
      const spaceBelow = window.innerHeight - bounds.bottom - 8;
      const spaceAbove = bounds.top - 8;
      const showAbove = spaceBelow < 180 && spaceAbove > spaceBelow;
      const maxHeight = Math.max(80, Math.min(240, showAbove ? spaceAbove : spaceBelow));
      const width = Math.min(Math.max(bounds.width, 180), window.innerWidth - 16);
      setPopupStyle({
        left: Math.max(8, Math.min(bounds.left, window.innerWidth - width - 8)),
        top: showAbove ? Math.max(8, bounds.top - maxHeight) : bounds.bottom,
        width,
        maxHeight,
      });
    };

    const closeOnOutsideClick = (event) => {
      if (
        !wrapperRef.current?.contains(event.target) &&
        !popupRef.current?.contains(event.target)
      ) {
        setOpen(false);
        setActiveIndex(-1);
      }
    };

    updatePopupPosition();
    window.addEventListener('resize', updatePopupPosition);
    window.addEventListener('scroll', updatePopupPosition, true);
    document.addEventListener('pointerdown', closeOnOutsideClick);
    return () => {
      window.removeEventListener('resize', updatePopupPosition);
      window.removeEventListener('scroll', updatePopupPosition, true);
      document.removeEventListener('pointerdown', closeOnOutsideClick);
    };
  }, [open]);

  const selectOption = (option) => {
    onChange(option.label);
    setOpen(false);
    setActiveIndex(-1);
    inputRef.current?.focus();
  };

  const handleKeyDown = (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((current) => {
        if (filteredOptions.length === 0) return -1;
        if (current < 0) return event.key === 'ArrowDown' ? 0 : filteredOptions.length - 1;
        const direction = event.key === 'ArrowDown' ? 1 : -1;
        return (current + direction + filteredOptions.length) % filteredOptions.length;
      });
    } else if (event.key === 'Enter' && open && activeIndex >= 0) {
      event.preventDefault();
      selectOption(filteredOptions[activeIndex]);
    } else if (event.key === 'Escape' && open) {
      event.preventDefault();
      setOpen(false);
      setActiveIndex(-1);
    }
  };

  const popup = open && createPortal(
    <div
      className="suite-combobox-options"
      id={`${id}-listbox`}
      ref={popupRef}
      role="listbox"
      style={popupStyle}
    >
      {filteredOptions.length > 0 ? filteredOptions.map((option, index) => (
        <div
          key={option.value}
          id={`${id}-option-${index}`}
          role="option"
          aria-selected={index === activeIndex}
          className={index === activeIndex ? 'suite-combobox-option is-active' : 'suite-combobox-option'}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => selectOption(option)}
        >
          {option.label}
        </div>
      )) : (
        <div className="suite-combobox-empty">No matching options</div>
      )}
    </div>,
    document.body,
  );

  return (
    <div className="suite-bulk-combobox" ref={wrapperRef}>
      <input
        ref={inputRef}
        aria-label={label}
        aria-invalid={Boolean(invalid)}
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={`${id}-listbox`}
        aria-activedescendant={activeIndex >= 0 ? `${id}-option-${activeIndex}` : undefined}
        role="combobox"
        className={invalid ? 'suite-bulk-invalid' : ''}
        disabled={disabled}
        value={value}
        placeholder={placeholder}
        onChange={(event) => {
          onChange(event.target.value);
          setShowAllOptions(false);
          setOpen(true);
          setActiveIndex(-1);
        }}
        onFocus={() => {
          setShowAllOptions(true);
          setOpen(true);
        }}
        onClick={() => setOpen(true)}
        onKeyDown={handleKeyDown}
        onPaste={onPaste}
      />
      <button
        className="suite-combobox-toggle"
        type="button"
        aria-label={`${open ? 'Hide' : 'Show'} ${label} options`}
        aria-expanded={open}
        disabled={disabled}
        tabIndex={-1}
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => {
          if (open) {
            setOpen(false);
          } else {
            setShowAllOptions(true);
            inputRef.current?.focus();
            setOpen(true);
          }
        }}
      >
        <VscChevronDown aria-hidden="true" />
      </button>
      {popup}
    </div>
  );
}

function TestCaseRowsTable({
  rows,
  setRows,
  categories,
  nextId,
  statusSets,
  shapes,
  rowErrors,
  setRowErrors,
  disabled,
  onMissingCategories,
}) {
  const columns = ['name', 'category', 'description', 'steps', 'expectedResult', 'statusSet', 'shape'];
  const labels = {
    name: 'Test case',
    category: 'Category',
    description: 'Description',
    steps: 'Steps',
    expectedResult: 'Expected result',
    statusSet: 'Status set',
    shape: 'Environment shape',
  };
  const update = (rowId, key, value) => {
    setRows((current) =>
      current.map((row) => (row.id === rowId ? { ...row, [key]: value } : row)),
    );
    setRowErrors((current) => {
      const rowError = current[rowId];
      if (!rowError) return current;
      const nextRowError = { ...rowError };
      delete nextRowError[key];
      if (key === 'name') delete nextRowError.request;
      const nextErrors = { ...current };
      if (Object.keys(nextRowError).length) {
        nextErrors[rowId] = nextRowError;
      } else {
        delete nextErrors[rowId];
      }
      return nextErrors;
    });
  };

  const paste = (event, rowIndex, columnIndex) => {
    const value = event.clipboardData?.getData('text');
    if (!value || (!value.includes('\t') && !value.includes('\n'))) {
      return;
    }
    event.preventDefault();
    const { rows: nextRows, changedCells } = nextPastedRows(
      value,
      columns,
      rowIndex,
      columnIndex,
      rows,
      () => allocateRowId(nextId),
    );
    setRows(nextRows);
    setRowErrors((current) => {
      let next = current;
      changedCells.forEach(({ rowId, key }) => {
        const rowError = next[rowId];
        if (!rowError) return;
        const nextRowError = { ...rowError };
        delete nextRowError[key];
        if (key === 'name') delete nextRowError.request;
        if (next === current) next = { ...current };
        if (Object.keys(nextRowError).length) {
          next[rowId] = nextRowError;
        } else {
          delete next[rowId];
        }
      });
      return next;
    });
  };

  const remove = (id) => setRows((current) => current.filter((row) => row.id !== id));
  const existingCategoryNames = new Set(
    categories.map((category) => category.name.toLocaleLowerCase()),
  );
  const missingNames = [
    ...new Map(
      rows
        .map((row) => row.category.trim())
        .filter((name) =>
          name && !existingCategoryNames.has(name.toLocaleLowerCase()),
        )
        .map((name) => [name.toLocaleLowerCase(), name]),
    ).values(),
  ];

  return (
    <>
      <div className="suite-bulk-table-wrap">
        <table className="suite-bulk-table testcase-bulk-table">
          <thead>
            <tr>
              {columns.map((key) => <th key={key} scope="col">{labels[key]}</th>)}
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={row.id}>
                {columns.map((key, columnIndex) => {
                  const error =
                    rowErrors[row.id]?.[key] ||
                    (key === 'name' ? rowErrors[row.id]?.request : '');
                  return (
                    <td key={key}>
                      {key === 'name' ? (
                        <input
                          aria-label={`${labels[key]}, row ${rowIndex + 1}`}
                          aria-invalid={Boolean(error)}
                          className={error ? 'suite-bulk-invalid' : ''}
                          disabled={disabled}
                          value={row[key]}
                          onChange={(event) => update(row.id, key, event.target.value)}
                          onPaste={(event) => paste(event, rowIndex, columnIndex)}
                        />
                      ) : ['description', 'steps', 'expectedResult'].includes(key) ? (
                        <textarea
                          aria-label={`${labels[key]}, row ${rowIndex + 1}`}
                          disabled={disabled}
                          value={row[key]}
                          onChange={(event) => update(row.id, key, event.target.value)}
                          onPaste={(event) => paste(event, rowIndex, columnIndex)}
                          rows={2}
                        />
                      ) : (
                        <SuiteComboBox
                          label={`${labels[key]}, row ${rowIndex + 1}`}
                          value={row[key]}
                          options={
                            key === 'category'
                              ? categories.map((category) => ({ value: category.id, label: category.name }))
                              : key === 'statusSet'
                                ? statusSets.map((statusSet) => ({ value: statusSet.id, label: statusSet.name }))
                                : shapes.map((shape) => ({ value: shape.id, label: shape.label }))
                          }
                          invalid={error}
                          disabled={disabled}
                          placeholder={key === 'shape' ? 'Optional' : ''}
                          onChange={(value) => update(row.id, key, value)}
                          onPaste={(event) => paste(event, rowIndex, columnIndex)}
                        />
                      )}
                      {error && <small className="suite-bulk-error">{error}</small>}
                    </td>
                  );
                })}
                <td>
                  <button
                    className="suite-bulk-remove"
                    type="button"
                    disabled={disabled}
                    aria-label={`Remove test case row ${rowIndex + 1}`}
                    onClick={() => remove(row.id)}
                  >
                    <VscClose aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {missingNames.length > 0 && (
        <button
          className="suite-bulk-missing-action"
          type="button"
          disabled={disabled}
          onClick={() => onMissingCategories(missingNames)}
        >
          CREATE {missingNames.length} MISSING CATEGOR{missingNames.length === 1 ? 'Y' : 'IES'}
        </button>
      )}
    </>
  );
}

export function TestCaseBulkDialog({
  suite,
  categories,
  resourcesReloadKey,
  onClose,
  onCreated,
  onOpenCategoryWizard,
  onOpenResourceWizard,
}) {
  const [rows, setRows] = useState([{ id: 1, name: '', category: '', description: '', steps: '', expectedResult: '', statusSet: '', shape: '' }]);
  const [statusSets, setStatusSets] = useState([]);
  const [shapes, setShapes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [optionsError, setOptionsError] = useState('');
  const [optionsReloadKey, setOptionsReloadKey] = useState(0);
  const [rowErrors, setRowErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const nextId = useRef(2);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setOptionsError('');
    Promise.all([loadPages('/status-sets/query'), loadPages('/environment-shapes/query')])
      .then(([nextStatusSets, nextShapes]) => {
        if (active) {
          setStatusSets(nextStatusSets);
          setShapes(nextShapes.map((shape) => ({
            ...shape,
            label: `Shape #${shape.id}`,
          })));
        }
      })
      .catch((error) => {
        if (active) {
          setOptionsError(error.message || 'Unable to load status sets and shapes.');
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
  }, [optionsReloadKey, resourcesReloadKey]);

  const addRow = () => {
    const id = allocateRowId(nextId);
    setRows((current) => [
      ...current,
      { id, name: '', category: '', description: '', steps: '', expectedResult: '', statusSet: '', shape: '' },
    ]);
  };

  const resolveName = (value, options, getLabel = (option) => option.name) =>
    options.find((option) => getLabel(option).toLocaleLowerCase() === value.trim().toLocaleLowerCase());

  const save = async () => {
    if (loading || saving) {
      return;
    }
    const validation = {};
    const categoryByName = new Map(
      categories.map((category) => [category.name.toLocaleLowerCase(), category]),
    );
    const resolved = rows.map((row) => {
      const errors = {};
      if (!row.name.trim()) errors.name = 'Required';
      const category = categoryByName.get(row.category.trim().toLocaleLowerCase());
      if (!category) errors.category = row.category.trim() ? 'Category does not exist' : 'Required';
      const statusSet = resolveName(row.statusSet, statusSets);
      if (!statusSet) errors.statusSet = row.statusSet.trim() ? 'Status set does not exist' : 'Required';
      const shape = row.shape.trim()
        ? resolveName(row.shape, shapes, (option) => option.label)
        : null;
      if (row.shape.trim() && !shape) errors.shape = 'Environment shape does not exist';
      if (Object.keys(errors).length) validation[row.id] = errors;
      return { row, category, statusSet, shape };
    });
    setRowErrors(validation);
    const validRows = resolved.filter(({ row }) => !validation[row.id]);
    if (validRows.length === 0) {
      return;
    }

    setSaving(true);
    const savedIds = new Set();
    const requestErrors = {};
    for (
      let offset = 0;
      offset < validRows.length;
      offset += TEST_CASE_CREATE_BATCH_SIZE
    ) {
      const batch = validRows.slice(
        offset,
        offset + TEST_CASE_CREATE_BATCH_SIZE,
      );
      try {
        const response = await api.post(
          '/test-cases',
          batch.map(({ row, category, statusSet, shape }) => ({
            category_id: category.id,
            status_set_id: statusSet.id,
            initial_version: {
              name: row.name.trim(),
              description: row.description.trim() || null,
              steps: row.steps.trim() || null,
              expected_result: row.expectedResult.trim() || null,
              environment_shape_id: shape?.id ?? null,
            },
          })),
        );
        if (
          !Array.isArray(response) ||
          response.length !== batch.length ||
          response.some((testCase) => !testCase?.id)
        ) {
          throw new Error('The API did not return every created test case.');
        }

        batch.forEach(({ row }, index) => {
          onCreated(response[index]);
          savedIds.add(row.id);
        });
      } catch (error) {
        const message =
          typeof error?.message === 'string'
            ? error.message
            : 'Unable to create this batch of test cases.';
        batch.forEach(({ row }) => {
          requestErrors[row.id] = { request: message };
        });
        break;
      }
    }
    setRows((current) => current.filter((row) => !savedIds.has(row.id)));
    setRowErrors({ ...validation, ...requestErrors });
    setSaving(false);
  };

  return (
    <div className="catalog-dialog-backdrop">
      <section
        className="catalog-dialog suite-bulk-dialog testcase-bulk-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="testcase-bulk-title"
      >
        <header className="catalog-dialog-header">
          <div>
            <p className="eyebrow">{suite.name} / TEST CASES</p>
            <h2 id="testcase-bulk-title">Add test cases</h2>
            <p>Paste a spreadsheet range in this order: Name, Category, Description, Steps, Expected result, Status set, Environment shape.</p>
          </div>
          <div className="suite-bulk-header-actions">
            <SuiteResourceMenu disabled={saving} onOpenResourceWizard={onOpenResourceWizard} />
            <button className="catalog-dialog-close" type="button" aria-label="Close test cases" disabled={saving} onClick={onClose}>
              <VscClose aria-hidden="true" />
            </button>
          </div>
        </header>
        {optionsError && (
          <div className="catalog-error suite-bulk-form-error" role="alert">
            <p>{optionsError}</p>
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => {
                setLoading(true);
                setOptionsError('');
                setOptionsReloadKey((key) => key + 1);
              }}
            >
              RETRY
            </button>
          </div>
        )}
        {loading && <p className="suite-bulk-loading">Loading status sets and environment shapes...</p>}
        {!loading && !optionsError && (
          <TestCaseRowsTable
            rows={rows}
            setRows={setRows}
            categories={categories}
            nextId={nextId}
            statusSets={statusSets}
            shapes={shapes}
            rowErrors={rowErrors}
            setRowErrors={setRowErrors}
            disabled={saving}
            onMissingCategories={onOpenCategoryWizard}
          />
        )}
        <footer className="case-dialog-actions">
          <button className="technical-button technical-button-secondary" type="button" disabled={saving} onClick={addRow}>
            <VscAdd aria-hidden="true" /> ADD ROW
          </button>
          <span className="suite-bulk-footer-spacer" />
          <button className="technical-button technical-button-secondary" type="button" disabled={saving} onClick={onClose}>CANCEL</button>
          <button className="technical-button" type="button" disabled={saving || loading || Boolean(optionsError)} onClick={save}>
            {saving ? 'SAVING...' : 'CREATE VALID ROWS'}
          </button>
        </footer>
      </section>
    </div>
  );
}

function SuiteResourceMenu({ disabled, onOpenResourceWizard }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="suite-resource-menu">
      <button
        className="technical-button technical-button-secondary suite-resource-trigger"
        type="button"
        disabled={disabled}
        aria-label="Create a status set or environment shape"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        <VscEllipsis aria-hidden="true" />
      </button>
      {open && (
        <div className="suite-resource-dropdown" role="menu">
          <button type="button" role="menuitem" onClick={() => { setOpen(false); onOpenResourceWizard('status-set'); }}>
            Create status set
          </button>
          <button type="button" role="menuitem" onClick={() => { setOpen(false); onOpenResourceWizard('environment-shape'); }}>
            Create environment shape
          </button>
        </div>
      )}
    </div>
  );
}
