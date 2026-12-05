import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { api } from './api/client';
import { VscAdd, VscClose, VscEllipsis, VscInfo } from 'react-icons/vsc';
import ConfirmationDialog from './ConfirmationDialog';
import TestCaseCreationDialog, {
  CatalogResourceDialog,
} from './TestCaseCreationDialog';
import {
  CategoryBulkDialog,
  TestCaseBulkDialog,
} from './SuiteBulkEditor';

const PAGE_SIZE = 500;

function getDialogFocusableElements(dialog) {
  return Array.from(dialog?.querySelectorAll(
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
  ) || []).filter(
    (element) =>
      element.getAttribute('aria-hidden') !== 'true' &&
      element.getClientRects().length > 0,
  );
}

function trapDialogTab(event, dialog) {
  if (event.key !== 'Tab' || !dialog) {
    return;
  }

  const items = getDialogFocusableElements(dialog);
  if (items.length === 0) {
    event.preventDefault();
    dialog.focus();
    return;
  }

  const first = items[0];
  const last = items[items.length - 1];
  if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
    event.preventDefault();
    first.focus();
  }
}

function ShapeSummary({ contract }) {
  if (!contract) {
    return <p>Not specified</p>;
  }
  const properties = contract.properties || {};
  const required = new Set(contract.required || []);
  const fields = Object.entries(properties);
  if (fields.length === 0) {
    return <p>No fields defined.</p>;
  }
  return (
    <dl className="shape-summary">
      {fields.map(([name, schema]) => {
        const type = Array.isArray(schema.type)
          ? schema.type.filter((item) => item !== 'null').join(' | ')
          : schema.type;
        return (
          <div key={name}>
            <dt>{name}</dt>
            <dd>
              {type || 'any'}
              {required.has(name) ? ' · required' : ' · optional'}
              {Array.isArray(schema.type) && schema.type.includes('null') ? ' · nullable' : ''}
              {schema['x-mutability'] ? ` · ${schema['x-mutability']}` : ''}
              {Array.isArray(schema.enum) ? ` · ${schema.enum.join(', ')}` : ''}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

function TestCaseDetails({ testCase }) {
  const version = testCase.tip_version;
  return (
    <div className="catalog-case-details">
      <dl className="catalog-case-detail-grid">
        <dt>Description</dt>
        <dd>{version.description || 'Not provided'}</dd>
        <dt>Steps</dt>
        <dd>{version.steps || 'Not provided'}</dd>
        <dt>Expected result</dt>
        <dd>{version.expected_result || 'Not provided'}</dd>
        <dt>Status set</dt>
        <dd>{testCase.status_set_name}</dd>
        <dt>Environment shape</dt>
        <dd><ShapeSummary contract={version.environment_shape} /></dd>
      </dl>
    </div>
  );
}

function TestCaseTableRow({ testCase, category }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <>
      <tr>
        <td>{category.name}</td>
        <td>{testCase.tip_version.name || `Test case #${testCase.id}`}</td>
        <td className="catalog-case-action-cell">
          <button
            aria-label={`${expanded ? 'Hide' : 'See'} details for ${testCase.tip_version.name || `test case ${testCase.id}`}`}
            aria-expanded={expanded}
            className="catalog-case-info-button"
            type="button"
            title={expanded ? 'Hide details' : 'See details'}
            onClick={() => setExpanded((current) => !current)}
          >
            <VscInfo aria-hidden="true" />
          </button>
        </td>
      </tr>
      {expanded && (
        <tr className="catalog-case-details-row">
          <td colSpan="3"><TestCaseDetails testCase={testCase} /></td>
        </tr>
      )}
    </>
  );
}

function TestSuiteDialog({ suite, onClose, onCaseCreated, onCategoryCreated }) {
  const [addingCase, setAddingCase] = useState(false);
  const [addingCategories, setAddingCategories] = useState(false);
  const [addingCases, setAddingCases] = useState(false);
  const [resourceMenuOpen, setResourceMenuOpen] = useState(false);
  const [resourceKind, setResourceKind] = useState('');
  const [resourcesReloadKey, setResourcesReloadKey] = useState(0);
  const [categoryInitialNames, setCategoryInitialNames] = useState([]);
  const [missingCategoriesPrompt, setMissingCategoriesPrompt] = useState(null);
  const backdropRef = useRef(null);
  const suiteDialogRef = useRef(null);
  const previousFocusRef = useRef(null);
  const resourceTriggerRef = useRef(null);
  const resourceOpenerRef = useRef(null);

  useEffect(() => {
    previousFocusRef.current = document.activeElement;
    suiteDialogRef.current?.focus();
    return () => {
      const previousFocus = previousFocusRef.current;
      if (previousFocus?.isConnected) {
        previousFocus.focus();
        return;
      }

      const fallback = document.querySelector('main, [role="main"], h1') || document.body;
      const addedTabIndex = !fallback.hasAttribute('tabindex');
      if (addedTabIndex) {
        fallback.setAttribute('tabindex', '-1');
      }
      fallback.focus();
      if (addedTabIndex) {
        fallback.removeAttribute('tabindex');
      }
    };
  }, []);

  useEffect(() => {
    if (!resourceKind) {
      return undefined;
    }

    const nestedDialog = backdropRef.current?.querySelector(
      '.catalog-dialog-nested [role="dialog"]',
    );
    if (!nestedDialog) {
      return undefined;
    }

    const suiteDialog = suiteDialogRef.current;
    const lowerDialogs = Array.from(
      backdropRef.current.querySelectorAll('[role="dialog"]'),
    ).filter(
      (dialog) =>
        dialog !== nestedDialog &&
        dialog !== suiteDialog,
    );
    const previousInertValues = lowerDialogs.map((dialog) => dialog.inert);
    lowerDialogs.forEach((dialog) => {
      dialog.inert = true;
    });
    nestedDialog.setAttribute('tabindex', '-1');
    nestedDialog.focus();
    return () => {
      lowerDialogs.forEach((dialog, index) => {
        dialog.inert = previousInertValues[index];
      });
      const opener = resourceOpenerRef.current;
      if (opener?.isConnected) {
        opener.focus();
      } else {
        suiteDialog?.focus();
      }
    };
  }, [resourceKind]);

  const casesByCategory = new Map();
  suite.test_cases.forEach((testCase) => {
    const cases = casesByCategory.get(testCase.category_id) || [];
    cases.push(testCase);
    casesByCategory.set(testCase.category_id, cases);
  });

  const openCategoryWizard = (missingNames = []) => {
    if (missingNames.length > 0) {
      setMissingCategoriesPrompt(missingNames);
      return;
    }
    setCategoryInitialNames([]);
    setAddingCategories(true);
  };

  const resolveMissingCategoriesPrompt = (prefill) => {
    setCategoryInitialNames(prefill ? missingCategoriesPrompt : []);
    setMissingCategoriesPrompt(null);
    setAddingCategories(true);
  };

  return (
    <div
      ref={backdropRef}
      className="catalog-dialog-backdrop"
      onKeyDown={(event) => {
        const dialog = resourceKind
          ? backdropRef.current?.querySelector('.catalog-dialog-nested [role="dialog"]')
          : suiteDialogRef.current?.contains(event.target)
            ? suiteDialogRef.current
            : null;
        trapDialogTab(event, dialog);
      }}
      onClick={(event) => {
        if (
          event.target === event.currentTarget &&
          !addingCase &&
          !addingCategories &&
          !addingCases &&
          !resourceKind
        ) {
          onClose();
        }
      }}
    >
      <section
        ref={suiteDialogRef}
        className="catalog-dialog suite-detail-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="catalog-dialog-title"
        tabIndex={-1}
        inert={Boolean(resourceKind)}
      >
        <header className="catalog-dialog-header">
          <div>
            <p className="eyebrow">TEST SUITE</p>
            <h2 id="catalog-dialog-title">{suite.name}</h2>
            <p>
              {suite.project_id ? `Project #${suite.project_id}` : 'Shared suite'}
              {' · '}{suite.categories.length} categories
              {' · '}{suite.test_cases.length} test cases
            </p>
          </div>
          <button className="catalog-dialog-close" type="button" aria-label="Close test suite" onClick={onClose}><VscClose aria-hidden="true" /></button>
        </header>
        <div className="suite-setup-toolbar">
          <button className="technical-button technical-button-secondary" type="button" onClick={() => openCategoryWizard()}>
            <VscAdd aria-hidden="true" /> CATEGORIES
          </button>
          <button className="technical-button" type="button" onClick={() => setAddingCases(true)}>
            <VscAdd aria-hidden="true" /> ADD TEST CASES
          </button>
          <div className="suite-resource-menu">
            <button
              className="technical-button technical-button-secondary suite-resource-trigger"
              type="button"
              aria-label="More suite setup options"
              aria-haspopup="menu"
              aria-expanded={resourceMenuOpen}
              ref={resourceTriggerRef}
              onClick={() => setResourceMenuOpen((open) => !open)}
            >
              <VscEllipsis aria-hidden="true" />
            </button>
            {resourceMenuOpen && (
              <div className="suite-resource-dropdown" role="menu">
                <button type="button" role="menuitem" onClick={() => {
                  resourceOpenerRef.current = resourceTriggerRef.current;
                  setResourceMenuOpen(false);
                  setResourceKind('status-set');
                }}>
                  Create status set
                </button>
                <button type="button" role="menuitem" onClick={() => {
                  resourceOpenerRef.current = resourceTriggerRef.current;
                  setResourceMenuOpen(false);
                  setResourceKind('environment-shape');
                }}>
                  Create environment shape
                </button>
                <div />
                <button type="button" role="menuitem" onClick={() => { setResourceMenuOpen(false); setAddingCase(true); }}>
                  Create test case with wizard
                </button>
              </div>
            )}
          </div>
        </div>
        <div className="catalog-case-table-wrap suite-case-table-wrap">
          <table className="catalog-case-table suite-case-table">
            <thead>
              <tr>
                <th scope="col">Category</th>
                <th scope="col">Test Case</th>
                <th scope="col" aria-label="Details" />
              </tr>
            </thead>
            <tbody>
              {suite.categories.flatMap((category) => {
                const cases = casesByCategory.get(category.id) || [];
                if (cases.length === 0) {
                  return (
                    <tr key={`empty-category-${category.id}`}>
                      <td>{category.name}</td>
                      <td className="catalog-empty-case">No test cases yet</td>
                      <td />
                    </tr>
                  );
                }
                return cases.map((testCase) => (
                  <TestCaseTableRow
                    key={testCase.id}
                    testCase={testCase}
                    category={category}
                  />
                ));
              })}
              <tr className="catalog-add-case-row">
                <td />
                <td colSpan="2">
                  <button
                    className="catalog-add-case-button"
                    type="button"
                    onClick={() => setAddingCases(true)}
                  >
                    Add test cases <VscAdd aria-hidden="true" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      {addingCase && (
        <TestCaseCreationDialog
          suite={suite}
          onClose={() => setAddingCase(false)}
          onCategoryCreated={(category) => onCategoryCreated(suite.id, category)}
          onCreated={(testCase, { addAnother }) => {
            onCaseCreated(suite.id, testCase);
            if (!addAnother) {
              setAddingCase(false);
            }
          }}
        />
      )}
      {addingCategories && (
        <CategoryBulkDialog
          suite={suite}
          categories={suite.categories}
          initialNames={categoryInitialNames}
          onClose={() => setAddingCategories(false)}
          onCreated={(created) => created.forEach((category) => onCategoryCreated(suite.id, category))}
        />
      )}
      {addingCases && (
        <TestCaseBulkDialog
          suite={suite}
          categories={suite.categories}
          resourcesReloadKey={resourcesReloadKey}
          onClose={() => setAddingCases(false)}
          onCreated={(testCase) => onCaseCreated(suite.id, testCase)}
          onOpenCategoryWizard={openCategoryWizard}
          onOpenResourceWizard={(kind) => {
            const activeElement = document.activeElement;
            const resourceMenu = activeElement?.closest('.suite-resource-menu');
            resourceOpenerRef.current =
              resourceMenu?.querySelector('.suite-resource-trigger') ||
              activeElement?.closest('button') ||
              activeElement;
            setResourceKind(kind);
          }}
        />
      )}
      {resourceKind && (
        <CatalogResourceDialog
          kind={resourceKind}
          onClose={() => setResourceKind('')}
          onCreated={() => {
            setResourceKind('');
            setResourcesReloadKey((key) => key + 1);
          }}
        />
      )}
      {missingCategoriesPrompt && (
        <ConfirmationDialog
          className="suite-confirmation-backdrop"
          title="Create missing categories?"
          message={`These categories are not in this suite: ${missingCategoriesPrompt.join(', ')}.`}
          confirmLabel="PREFILL TABLE"
          alternativeLabel="OPEN EMPTY TABLE"
          onAlternative={() => resolveMissingCategoriesPrompt(false)}
          onCancel={() => setMissingCategoriesPrompt(null)}
          onConfirm={() => resolveMissingCategoriesPrompt(true)}
        />
      )}
    </div>
  );
}

function TestCatalogPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [suites, setSuites] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedSuite, setSelectedSuite] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    const loadSuites = async () => {
      setLoading(true);
      setError('');
      try {
        const allSuites = [];
        let offset = 0;
        let page;
        do {
          page = await api.post('/test-suites/query', {
            queries: [{}],
            offset,
            limit: PAGE_SIZE,
          });
          allSuites.push(...page);
          offset += page.length;
        } while (page.length === PAGE_SIZE);
        if (active) {
          setSuites(allSuites);
        }
      } catch (loadError) {
        if (active) {
          setError(loadError.message || 'Unable to load test suites.');
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    loadSuites();
    return () => {
      active = false;
    };
  }, [reloadKey]);

  useEffect(() => {
    const targetId = location.state?.selectedSuiteId;
    if (!targetId || loading) {
      return;
    }
    const targetSuite = suites.find((item) => item.id === targetId);
    if (targetSuite) {
      setSelectedSuite(targetSuite);
      navigate('/test-catalog', { replace: true, state: null });
    }
  }, [location.state, loading, navigate, suites]);

  const updateCategory = (suiteId, category) => {
    setSuites((current) =>
      current.map((item) =>
        item.id === suiteId &&
        !item.categories.some((existing) => existing.id === category.id)
          ? { ...item, categories: [...item.categories, category] }
          : item,
      ),
    );
    setSelectedSuite((current) =>
      current?.id === suiteId &&
      !current.categories.some((existing) => existing.id === category.id)
        ? { ...current, categories: [...current.categories, category] }
        : current,
    );
  };

  const updateCase = (suiteId, testCase) => {
    setSuites((current) =>
      current.map((item) =>
        item.id === suiteId
          ? { ...item, test_cases: [...item.test_cases, testCase] }
          : item,
      ),
    );
    setSelectedSuite((current) =>
      current?.id === suiteId
        ? { ...current, test_cases: [...current.test_cases, testCase] }
        : current,
    );
  };

  return (
    <main className="catalog-page">
      <header className="catalog-page-heading">
        <p className="eyebrow">TEST MANAGEMENT</p>
        <div className="catalog-heading-row">
          <div>
            <h1>Test Catalog</h1>
            <p>Choose a test suite to view its categories and test cases.</p>
          </div>
          <button className="technical-button" type="button" onClick={() => navigate('/test-catalog/create')}>
            <VscAdd aria-hidden="true" /> CREATE TEST SUITE
          </button>
        </div>
      </header>

      {loading && <p className="catalog-message">Loading test suites...</p>}
      {error && (
        <div className="catalog-error" role="alert">
          <p>Unable to load test suites: {error}</p>
          <button className="technical-button technical-button-secondary" type="button" onClick={() => setReloadKey((key) => key + 1)}>RETRY</button>
        </div>
      )}
      {!loading && !error && suites.length === 0 && (
        <p className="catalog-message">No test suites are available. Create a suite to get started.</p>
      )}
      {!loading && !error && suites.length > 0 && (
        <div className="catalog-suite-list">
          {suites.map((suite) => (
            <article className="catalog-suite-row" key={suite.id}>
              <button className="catalog-suite-name" type="button" onClick={() => setSelectedSuite(suite)}>
                {suite.name}
              </button>
              <span className="catalog-case-count">
                {suite.categories.length} categor{suite.categories.length === 1 ? 'y' : 'ies'}
                {' · '}{suite.test_cases.length} test case{suite.test_cases.length === 1 ? '' : 's'}
              </span>
            </article>
          ))}
        </div>
      )}

      {selectedSuite && (
        <TestSuiteDialog
          suite={selectedSuite}
          onClose={() => setSelectedSuite(null)}
          onCaseCreated={updateCase}
          onCategoryCreated={updateCategory}
        />
      )}
    </main>
  );
}

export default TestCatalogPage;
