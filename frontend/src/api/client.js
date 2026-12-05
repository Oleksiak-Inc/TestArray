const API_BASE_URL =
  process.env.REACT_APP_API_BASE_URL || "http://localhost:8000/api/v1";
let authSessionGeneration = 0;

export function setAuthSessionGeneration(generation) {
  authSessionGeneration = generation;
}

async function request(
  path,
  { method = "GET", body, headers, auth = true } = {}
) {
  const requestSessionGeneration = authSessionGeneration;
  const isFormData =
    typeof FormData !== "undefined" && body instanceof FormData;
  const options = {
    method,
    credentials: "include",
    headers: {
      ...(!isFormData ? { "Content-Type": "application/json" } : {}),
      ...(headers || {}),
    },
  };

  if (body !== undefined) {
    options.body = isFormData ? body : JSON.stringify(body);
  }

  if (!auth) {
    delete options.headers["Content-Type"];
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch (error) {
    if (error instanceof TypeError) {
      window.dispatchEvent(new Event("api:server-unavailable"));
    }
    throw error;
  }

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const responseBody = await response.text();
  let data = responseBody;
  if (isJson && responseBody) {
    try {
      data = JSON.parse(responseBody);
    } catch {
      // Keep the decoded response text so HTTP errors retain their message.
    }
  }

  if (!response.ok) {
    const message =
      data && (data.message || data.detail || data.error)
        ? data.message || data.detail || data.error
        : "Request failed";
    if (
      auth &&
      response.status === 401 &&
      typeof message === "string" &&
      /^(missing|invalid) session secret$|^invalid session$/i.test(message)
    ) {
      window.dispatchEvent(
        new CustomEvent("auth:session-expired", {
          detail: { sessionGeneration: requestSessionGeneration },
        })
      );
    }

    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  return data;
}

export const api = {
  get: (path, options) =>
    request(path, {
      ...options,
      method: "GET",
    }),

  post: (path, body, options) =>
    request(path, {
      ...options,
      method: "POST",
      body,
    }),

  put: (path, body, options) =>
    request(path, {
      ...options,
      method: "PUT",
      body,
    }),

  patch: (path, body, options) =>
    request(path, {
      ...options,
      method: "PATCH",
      body,
    }),

  delete: (path, options) =>
    request(path, {
      ...options,
      method: "DELETE",
    }),
};

export function isServerUnavailableError(error) {
  return error instanceof TypeError;
}