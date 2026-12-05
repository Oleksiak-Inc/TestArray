import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { authApi } from "./api/auth";

function Login({ onLoginSuccess }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [loginStatus, setLoginStatus] = useState(
    ""
  );
  const [logoutNotice] = useState(
    location.state?.logoutError || ""
  );
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoginStatus("");
    setIsSubmitting(true);

    const email = event.target.email.value;
    const password = event.target.password.value;

    try {
      const response = await authApi.login({
        email,
        password,
      });

      if (!Array.isArray(response) || response.length === 0) {
        throw new Error("The login response did not contain a session.");
      }

      await onLoginSuccess(response[0]);
      const returnPath = location.state?.from;
      navigate(
        typeof returnPath === "string" &&
          returnPath.startsWith("/") &&
          !returnPath.startsWith("//")
          ? returnPath
          : "/dashboard",
        { replace: true }
      );
    } catch (error) {
      setLoginStatus(error.message || "Login failed. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="login-container">
      <form className="credentials-form" onSubmit={handleSubmit}>
        <h3 className="Form-title">Login</h3>

        <label htmlFor="email">Email</label>
        <input
          id="email"
          name="email"
          className="form-input"
          type="email"
          autoComplete="email"
          required
          onChange={() => setLoginStatus("")}
        />
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          className="form-input"
          type="password"
          autoComplete="current-password"
          required
          onChange={() => setLoginStatus("")}
        />

        <button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Signing in..." : "Login"}
        </button>
        {loginStatus && (
          <p className="login-status login-status-error" aria-live="polite">
            {loginStatus}
          </p>
        )}
        {logoutNotice && (
          <p className="login-status login-status-error" aria-live="polite">
            {logoutNotice}
          </p>
        )}
      </form>

      <div className="credentials-links">
        <p>Don't have an account?</p>
        <Link to="/register">Register here!</Link>
      </div>
    </div>
  );
}

export default Login;