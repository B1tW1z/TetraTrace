// TetraTrace — b1tw1z:3
// Newline-delimited JSON (application/x-ndjson) for the assistant's streamed replies.

/**
 * Returns a parser: push(text) as chunks arrive, end() when the stream closes. Each complete
 * line is parsed and passed to onEvent; a line split across chunks waits for its end.
 * Blank lines are skipped; a line that is not JSON throws (the stream is broken).
 */
export function createNdjsonParser(onEvent) {
  let buffer = "";
  const emit = (line) => {
    const text = line.trim();
    if (text) onEvent(JSON.parse(text));
  };
  return {
    push(chunk) {
      buffer += chunk;
      const lines = buffer.split("\n");
      buffer = lines.pop();
      lines.forEach(emit);
    },
    end() {
      const rest = buffer;
      buffer = "";
      emit(rest);
    },
  };
}

/**
 * Reads a fetch() body (ReadableStream of bytes) as NDJSON, calling onEvent for every event.
 * Resolves with the last event of type "final", or null if the stream had none.
 */
export async function readNdjsonStream(body, onEvent = () => {}) {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8");
  let final = null;
  const parser = createNdjsonParser((event) => {
    if (event && event.type === "final") final = event;
    onEvent(event);
  });
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parser.push(decoder.decode(value, { stream: true }));
  }
  parser.push(decoder.decode());
  parser.end();
  return final;
}
