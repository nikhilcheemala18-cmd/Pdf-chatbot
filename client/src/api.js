const BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function parseErrorDetail(response) {
  try {
    const body = await response.json();
    return body?.detail || body?.message || "";
  } catch (_) {
    return "";
  }
}

async function parseJsonOrThrow(response, fallbackMessage) {
  try {
    return await response.json();
  } catch (_) {
    throw new Error(fallbackMessage);
  }
}

export async function createSession() {
  let response;
  try {
    response = await fetch(`${BASE_URL}/session`, { method: "POST" });
  } catch (err) {
    throw new Error("Network error: could not reach the server to start a session.");
  }
  if (!response.ok) {
    throw new Error(`Could not start a session (status ${response.status}).`);
  }
  return parseJsonOrThrow(response, "Session started but the response could not be parsed.");
}

export async function getSession(sessionId) {
  let response;
  try {
    response = await fetch(`${BASE_URL}/session/${sessionId}`);
  } catch (err) {
    throw new Error("Network error: could not reach the server to load the session.");
  }
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Could not load session (status ${response.status}).`);
  }
  return parseJsonOrThrow(response, "Session loaded but the response could not be parsed.");
}

export async function uploadPDF(file, sessionId) {
  if (!file) {
    throw new Error("No file provided for upload.");
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("session_id", sessionId);

  let response;
  try {
    response = await fetch(`${BASE_URL}/upload`, {
      method: "POST",
      body: formData,
    });
  } catch (err) {
    throw new Error("Network error: could not reach the server to upload the file.");
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new Error(
      detail
        ? `Upload failed (${response.status}): ${detail}`
        : `Upload failed with status ${response.status}.`
    );
  }

  return parseJsonOrThrow(response, "Upload succeeded but the server response could not be parsed.");
}

export async function removeDocument(documentId, sessionId) {
  let response;
  try {
    response = await fetch(
      `${BASE_URL}/document/${documentId}?session_id=${encodeURIComponent(sessionId)}`,
      { method: "DELETE" }
    );
  } catch (err) {
    throw new Error("Network error: could not reach the server to remove the document.");
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new Error(
      detail
        ? `Could not remove document (${response.status}): ${detail}`
        : `Could not remove document (status ${response.status}).`
    );
  }

  return parseJsonOrThrow(response, "Document removed but the server response could not be parsed.");
}

export async function askQuestion(question, sessionId) {
  if (!question || !question.trim()) {
    throw new Error("Question text cannot be empty.");
  }
  if (!sessionId) {
    throw new Error("Missing session id for the conversation.");
  }

  let response;
  try {
    response = await fetch(`${BASE_URL}/query`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ query: question, session_id: sessionId }),
    });
  } catch (err) {
    throw new Error("Network error: could not reach the server to ask the question.");
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new Error(
      detail
        ? `Query failed (${response.status}): ${detail}`
        : `Query failed with status ${response.status}.`
    );
  }

  return parseJsonOrThrow(response, "Query succeeded but the server response could not be parsed.");
}
