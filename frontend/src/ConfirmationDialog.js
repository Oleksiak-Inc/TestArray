import { useEffect, useRef } from "react";

function ConfirmationDialog({
  title,
  message,
  confirmLabel = "CONFIRM",
  alternativeLabel,
  onAlternative,
  className = "",
  isSubmitting = false,
  onCancel,
  onConfirm,
}) {
  const dialogRef = useRef(null);
  const previousFocusRef = useRef(null);

  useEffect(() => {
    previousFocusRef.current = document.activeElement;
    dialogRef.current?.focus();
    return () => {
      const previousFocus = previousFocusRef.current;
      if (previousFocus?.isConnected) {
        previousFocus.focus();
        return;
      }

      const fallback = document.querySelector("main, [role='main'], h1") || document.body;
      const addedTabIndex = !fallback.hasAttribute("tabindex");
      if (addedTabIndex) {
        fallback.setAttribute("tabindex", "-1");
      }
      fallback.focus();
      if (addedTabIndex) {
        fallback.removeAttribute("tabindex");
      }
    };
  }, []);

  return (
    <div
      className={`confirmation-backdrop ${className}`.trim()}
      onClick={(event) => {
        if (event.target === event.currentTarget && !isSubmitting) {
          onCancel();
        }
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !isSubmitting) {
          event.preventDefault();
          onCancel();
          return;
        }
        if (event.key === "Tab") {
          const dialog = dialogRef.current;
          const focusable = dialog?.querySelectorAll(
            'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          );
          const items = Array.from(focusable || []).filter(
            (element) =>
              element.getAttribute("aria-hidden") !== "true" &&
              element.getClientRects().length > 0,
          );

          if (items.length === 0) {
            event.preventDefault();
            dialog?.focus();
            return;
          }

          const first = items[0];
          const last = items[items.length - 1];
          if (event.shiftKey && (document.activeElement === first || !dialog?.contains(document.activeElement))) {
            event.preventDefault();
            last.focus();
          } else if (!event.shiftKey && (document.activeElement === last || !dialog?.contains(document.activeElement))) {
            event.preventDefault();
            first.focus();
          }
        }
      }}
    >
      <section
        aria-labelledby="confirmation-title"
        aria-modal="true"
        className="confirmation-dialog"
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
      >
        <p className="eyebrow">CONFIRM ACTION</p>
        <h2 id="confirmation-title">{title}</h2>
        <p className="confirmation-message">{message}</p>
        <div className="project-form-actions">
          {alternativeLabel && onAlternative && (
            <button
              className="technical-button technical-button-secondary"
              type="button"
              disabled={isSubmitting}
              onClick={onAlternative}
            >
              {alternativeLabel}
            </button>
          )}
          <button
            className="technical-button technical-button-secondary"
            type="button"
            disabled={isSubmitting}
            onClick={onCancel}
          >
            CANCEL
          </button>
          <button
            className="technical-button"
            type="button"
            disabled={isSubmitting}
            onClick={onConfirm}
          >
            {isSubmitting ? "CREATING..." : confirmLabel}
          </button>
        </div>
      </section>
    </div>
  );
}

export default ConfirmationDialog;
