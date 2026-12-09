import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { api } from './api/client';
import RunExecutionsPage from './RunExecutionsPage';

jest.mock('react-router-dom', () => ({
  Link: ({ children }) => children,
  useNavigate: () => jest.fn(),
  useParams: () => ({ runId: '42' }),
}));

jest.mock('./api/client', () => ({
  api: {
    post: jest.fn(),
    postBlob: jest.fn(),
  },
}));

jest.mock('./useClickOutside', () => ({
  useClickOutside: jest.fn(),
}));

jest.mock('html2canvas', () => jest.fn());

global.IS_REACT_ACT_ENVIRONMENT = true;
global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

const execution = {
  id: 100,
  run_id: 42,
  test_case_version_id: 7,
  test_suite_name: 'Payments',
  environment: { region: 'west' },
  assigned_to: null,
  assigned_to_first_name: null,
  assigned_to_last_name: null,
  assigned_to_email: null,
  valid: true,
  started_at: null,
  completed_at: null,
  running: false,
  state: 'not_started',
  revision_number: 1,
  environment_group_id: 'environment-west',
  test_case_version: {
    id: 7,
    test_case_id: 9,
    name: 'Checkout',
    category_id: 11,
    category_name: 'Orders',
    test_suite_name: 'Payments',
    environment_shape_id: 3,
    environment_shape: { properties: { region: { type: 'string' } } },
    statuses: [],
  },
};

const run = {
  id: 42,
  name: 'Release run',
  project_id: 10,
  started_at: null,
  done_at: null,
};

const page = {
  run_id: 42,
  executions: [execution],
  next_cursor: null,
  previous_cursor: null,
  has_next: false,
  has_previous: false,
};

const filterOptions = {
  run_id: 42,
  total_execution_count: 1,
  completed_execution_count: 0,
  environments: [
    {
      group_id: execution.environment_group_id || 'environment-west',
      environment_shape_id: 3,
      environment_shape: { properties: { region: { type: 'string' } } },
      environment: { region: 'west' },
      label: 'region: west',
      execution_count: 1,
    },
  ],
  suites: [{ id: 5, name: 'Payments' }],
  categories: [{ id: 11, name: 'Orders', suite_id: 5 }],
  assignees: [{ id: null, label: 'UNASSIGNED', email: null }],
};

const analytics = {
  run_id: 42,
  run_name: 'Release run',
  run_span_seconds: null,
  total_effort_seconds: null,
  timing_provisional: false,
  timing_coverage: {
    execution_count: 1,
    usable_execution_count: 0,
    complete: false,
    coverage_state: 'unavailable',
  },
  categories: [],
};

describe('RunExecutionsPage query flow', () => {
  let container;
  let root;

  beforeEach(() => {
    window.scrollTo = jest.fn();
    api.post.mockReset().mockImplementation((path, requestBody) => {
      if (path === '/runs/query') {
        return Promise.resolve([run]);
      }
      if (path === '/runs/42/executions/query') {
        if (requestBody.filters?.test_case_search) {
          return Promise.resolve([{ ...page, executions: [] }]);
        }
        return Promise.resolve([page]);
      }
      if (path === '/runs/42/execution-filters/query') {
        return Promise.resolve([filterOptions]);
      }
      if (path === '/analytics/runs/42/categories/query') {
        return Promise.resolve([analytics]);
      }
      if (path === '/projects/query') {
        return Promise.resolve([{ id: 10, name: 'Project' }]);
      }
      if (path === '/project-memberships/query') {
        return Promise.resolve([]);
      }
      return Promise.resolve([]);
    });
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
  });

  async function renderPage() {
    await act(async () => {
      root.render(<RunExecutionsPage currentUser={{ id: 7 }} />);
    });
  }

  test('requests filter options and a compact execution window for the run', async () => {
    await renderPage();

    const requestedPaths = api.post.mock.calls.map(([path]) => path);
    expect(requestedPaths).toContain('/runs/42/execution-filters/query');
    expect(requestedPaths).toContain('/runs/42/executions/query');
    expect(requestedPaths).not.toContain('/runs/with-executions/query');
    expect(api.post).toHaveBeenCalledWith(
      '/runs/42/executions/query',
      expect.objectContaining({ target_size: 50, cursor: null }),
    );
  });

  test('loads the timing summary in the background but defers environment analytics', async () => {
    await renderPage();

    const requestedPaths = api.post.mock.calls.map(([path]) => path);
    expect(requestedPaths).toContain('/analytics/runs/42/categories/query');
    expect(requestedPaths).not.toContain(
      '/analytics/runs/42/environments/query',
    );
  });

  test('environment regex search narrows options without filtering execution rows', async () => {
    await renderPage();
    await act(async () => {
      await Promise.resolve();
    });
    expect(container.textContent).toContain('Checkout');

    const showFilters = container.querySelector(
      'button[aria-label="Show filters pane"]',
    );
    await act(async () => {
      showFilters.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    const environmentSearch = container.querySelector(
      'input[placeholder="Regex search environments..."]',
    );
    const setValue = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      'value',
    ).set;
    await act(async () => {
      setValue.call(environmentSearch, 'north');
      environmentSearch.dispatchEvent(new Event('input', { bubbles: true }));
    });

    expect(container.textContent).toContain('Checkout');
  });

  test('test-case-name filtering treats regex punctuation literally', async () => {
    await renderPage();
    await act(async () => {
      await Promise.resolve();
    });
    expect(container.textContent).toContain('Checkout');

    const showFilters = container.querySelector(
      'button[aria-label="Show filters pane"]',
    );
    await act(async () => {
      showFilters.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    const caseSearch = container.querySelector(
      'input[placeholder*="test cases"]',
    );
    const setValue = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      'value',
    ).set;
    await act(async () => {
      setValue.call(caseSearch, '^checkout$');
      caseSearch.dispatchEvent(new Event('input', { bubbles: true }));
    });

    expect(container.textContent).toContain('Checkout');
    const applyButton = [...container.querySelectorAll('button')].find(
      (button) => button.textContent.trim() === 'APPLY',
    );
    await act(async () => {
      applyButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await Promise.resolve();
    });
    expect(container.textContent).not.toContain('Checkout');
  });

  test('does not send draft row filters until Apply is pressed', async () => {
    await renderPage();
    await act(async () => {
      await Promise.resolve();
    });

    const showFilters = container.querySelector(
      'button[aria-label="Show filters pane"]',
    );
    await act(async () => {
      showFilters.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    const caseSearch = container.querySelector(
      'input[placeholder*="test cases"]',
    );
    const setValue = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      'value',
    ).set;
    await act(async () => {
      setValue.call(caseSearch, 'refund');
      caseSearch.dispatchEvent(new Event('input', { bubbles: true }));
    });

    const queryPath = '/runs/42/executions/query';
    expect(
      api.post.mock.calls.filter(([path]) => path === queryPath),
    ).toHaveLength(1);

    const applyButton = [...container.querySelectorAll('button')].find(
      (button) => button.textContent.trim() === 'APPLY',
    );
    await act(async () => {
      applyButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await Promise.resolve();
    });

    const queryCalls = api.post.mock.calls.filter(
      ([path]) => path === queryPath,
    );
    expect(queryCalls).toHaveLength(2);
    expect(queryCalls[1][1].filters.test_case_search).toBe('refund');
  });
});
