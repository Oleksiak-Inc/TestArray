import React from "react";
import { userApi } from "./api/user";
import { Link, useNavigate } from "react-router-dom";

function Register() {
  const navigate = useNavigate();
  const [status, setStatus] = React.useState("");
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setStatus("");

    const firstName = event.target.firstName.value;
    const lastName = event.target.lastName.value;
    const email = event.target.email.value;
    const password = event.target.password.value;
    const confirmPassword = event.target.confirmPassword.value;

    if (password !== confirmPassword) {
      setStatus("Passwords do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      const response = await userApi.register({
        first_name: firstName,
        last_name: lastName,
        email: email,
        password: password,
      });

      if (!Array.isArray(response) || response.length === 0) {
        throw new Error("Registration did not return a created account.");
      }
      navigate("/registration-success");
    } catch (error) {
      setStatus(error.message || "Registration failed. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="register-container">
      <form className="credentials-form" onSubmit={handleSubmit}>
        <h3 className="Form-title">Register</h3>
        <label htmlFor="firstName">First name</label>
        <input id="firstName" name="firstName" className="form-input" type="text" autoComplete="given-name" required />
        <label htmlFor="lastName">Last name</label>
        <input id="lastName" name="lastName" className="form-input" type="text" autoComplete="family-name" required />
        <label htmlFor="email">Email</label>
        <input id="email" name="email" className="form-input" type="email" autoComplete="email" required />
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          className="form-input"
          type="password"
          autoComplete="new-password"
          required
          onChange={() => {
            if (status === "Passwords do not match.") {
              setStatus("");
            }
          }}
        />
        <label htmlFor="confirmPassword">Confirm password</label>
        <input
          id="confirmPassword"
          name="confirmPassword"
          className="form-input"
          type="password"
          autoComplete="new-password"
          required
          onChange={() => {
            if (status === "Passwords do not match.") {
              setStatus("");
            }
          }}
        />
        <button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Registering..." : "Register"}
        </button>
        {status && <p role="alert" aria-live="polite">{status}</p>}
      </form>
      <div className="credentials-links">
        <p>Already have an account?</p>
        <Link to="/login">Login here!</Link>
      </div>
    </div>
  );
}
export default Register;