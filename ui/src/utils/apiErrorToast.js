// TetraTrace — b1tw1z:3
// A refused request (HTTP 403, e.g. a read-only role pressing "New case") that no page
// handled must not fail silently: show the server's reason in the global snackbar.

/** The message to show for an unhandled error, or null when it is not a 403 from the API. */
export function forbiddenMessage(error) {
  const response = error && error.response;
  if (!response || response.status !== 403) return null;
  const detail = response.data && response.data.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  return "You do not have permission to do that.";
}

/** Wire the handlers: Vue errors (async handlers) and promise rejections nobody caught. */
export function installApiErrorToasts(app, emit, target = window) {
  const previous = app.config.errorHandler;
  app.config.errorHandler = (error, instance, info) => {
    const message = forbiddenMessage(error);
    if (message) {
      emit({ message, color: "error", timeout: 6000 });
      return;
    }
    if (previous) previous(error, instance, info);
    else console.error(error); // what Vue does without a handler
  };
  target.addEventListener("unhandledrejection", (event) => {
    const message = forbiddenMessage(event.reason);
    if (!message) return;
    emit({ message, color: "error", timeout: 6000 });
    event.preventDefault();
  });
}
