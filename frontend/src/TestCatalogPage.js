import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { VscAdd } from 'react-icons/vsc';
import { api } from './api/client';

const PAGE_SIZE = 500;

function TestCatalogPage() {
  const navigate = useNavigate();
  const [suites, setSuites] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    const loadSuites = async () => {
      setLoading(true);
      setError('');
      try {
        const allSuites = [];
        for (let offset = 0; ; offset += PAGE_SIZE) {
          const page = await api.post('/test-suites/query', {
            queries: [{}],
            offset,
            limit: PAGE_SIZE,
          });
          allSuites.push(...page);
          if (page.length < PAGE_SIZE) break;
        }
        if (active) setSuites(allSuites);
      } catch (loadError) {
        if (active) setError(loadError.message || 'Unable to load test suites.');
      } finally {
        if (active) setLoading(false);
      }
    };
    loadSuites();
    return () => {
      active = false;
    };
  }, [reloadKey]);

  return (
    <main className="catalog-page">
      <header className="catalog-page-heading">
        <p className="eyebrow">TEST MANAGEMENT</p>
        <div className="catalog-heading-row">
          <div>
            <h1>Test Catalog</h1>
            <p>Choose a test suite to view its categories and test cases.</p>
          </div>
          <button
            className="technical-button"
            type="button"
            onClick={() => navigate('/test-catalog/create')}
          >
            <VscAdd aria-hidden="true" /> CREATE TEST SUITE
          </button>
        </div>
      </header>

      {loading && <p className="catalog-message">Loading test suites...</p>}
      {error && (
        <div className="catalog-error" role="alert">
          <p>Unable to load test suites: {error}</p>
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            RETRY
          </button>
        </div>
      )}
      {!loading && !error && suites.length === 0 && (
        <p className="catalog-message">No test suites are available. Create a suite to get started.</p>
      )}
      {!loading && !error && suites.length > 0 && (
        <div className="catalog-suite-list">
          {suites.map((suite) => (
            <article className="catalog-suite-row" key={suite.id}>
              <button
                className="catalog-suite-name"
                type="button"
                onClick={() => navigate(`/test-catalog/suites/${suite.id}`)}
              >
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
    </main>
  );
}

export default TestCatalogPage;
