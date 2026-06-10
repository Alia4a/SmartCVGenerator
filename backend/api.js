/**
 * SmartCV API Client
 * ─────────────────────────────────────────────────────────────
 * Centralises all HTTP calls to the FastAPI backend.
 * Token is stored in localStorage and sent as a Bearer header.
 *
 * Usage (from index.html or any page script):
 *   import api from './api.js';
 *   const token = await api.auth.login(email, password);
 *   const cvs   = await api.cvs.list();
 */

const BASE_URL = "http://localhost:8000"; // change to production URL when deployed

// ── Token helpers ─────────────────────────────────────────────────
const token = {
  get:    ()      => localStorage.getItem("smartcv_token"),
  set:    (t)     => localStorage.setItem("smartcv_token", t),
  remove: ()      => localStorage.removeItem("smartcv_token"),
  exists: ()      => !!localStorage.getItem("smartcv_token"),
};

// ── Core fetch wrapper ────────────────────────────────────────────
async function request(method, path, body = null, auth = true, timeoutMs = 90000) {
  const headers = { "Content-Type": "application/json" };

  if (auth && token.exists()) {
    headers["Authorization"] = `Bearer ${token.get()}`;
  }

  const options = { method, headers };
  if (body) options.body = JSON.stringify(body);

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  options.signal = controller.signal;

  let res;
  try {
    res = await fetch(`${BASE_URL}${path}`, options);
  } catch (err) {
    clearTimeout(timer);
    if (err.name === "AbortError") {
      throw new Error("Request timed out. The AI service is taking too long — please try again.");
    }
    throw err;
  }
  clearTimeout(timer);

  // No content (e.g. 204)
  if (res.status === 204) return null;

  const data = await res.json();

  if (!res.ok) {
    // FastAPI returns { detail: "..." }
    const message = typeof data.detail === "string"
      ? data.detail
      : JSON.stringify(data.detail);
    throw new Error(message);
  }

  return data;
}

const get  = (path, auth = true)        => request("GET",    path, null, auth);
const post = (path, body, auth = true)  => request("POST",   path, body, auth);
const put  = (path, body, auth = true)  => request("PUT",    path, body, auth);
const del  = (path, auth = true)        => request("DELETE", path, null, auth);


// ══════════════════════════════════════════════════════════════════
// AUTH
// ══════════════════════════════════════════════════════════════════
const auth = {
  /**
   * Register a new user. Returns an access token.
   * @param {object} payload - { first_name, last_name, email, password, university? }
   */
  async register(payload) {
    const data = await post("/auth/register", payload, false);
    token.set(data.access_token);
    return data;
  },

  /**
   * Log in. Returns an access token.
   * @param {string} email
   * @param {string} password
   */
  async login(email, password) {
    const data = await post("/auth/login", { email, password }, false);
    token.set(data.access_token);
    return data;
  },

  /** Remove the stored token (client-side logout). */
  logout() {
    token.remove();
  },

  isLoggedIn: () => token.exists(),
};


// ══════════════════════════════════════════════════════════════════
// USERS
// ══════════════════════════════════════════════════════════════════
const users = {
  /** Get the current user's profile. */
  me: () => get("/users/me"),

  /**
   * Update profile fields.
   * @param {object} payload - { first_name?, last_name?, university? }
   */
  update: (payload) => put("/users/me", payload),

  /**
   * Change password.
   * @param {string} currentPassword
   * @param {string} newPassword
   */
  changePassword: (currentPassword, newPassword) =>
    put("/users/me/password", {
      current_password: currentPassword,
      new_password: newPassword,
    }),

  /** Permanently delete the account. */
  deleteAccount: () => del("/users/me"),
};


// ══════════════════════════════════════════════════════════════════
// CVs
// ══════════════════════════════════════════════════════════════════
const cvs = {
  /** List all CVs for the current user (summary). */
  list: () => get("/cvs/"),

  /** Get full CV data by ID. */
  get: (id) => get(`/cvs/${id}`),

  /**
   * Create a new CV.
   * @param {object} payload - see CreateCVRequest schema
   */
  create: (payload) => post("/cvs/", payload),

  /**
   * Update an existing CV (partial update supported).
   * @param {number} id
   * @param {object} payload - see UpdateCVRequest schema
   */
  update: (id, payload) => put(`/cvs/${id}`, payload),

  /** Delete a CV by ID. */
  delete: (id) => del(`/cvs/${id}`),

  /** Get ATS scores for a generated CV. */
  score: (id) => get(`/cvs/${id}/score`),
};


// ══════════════════════════════════════════════════════════════════
// AI
// ══════════════════════════════════════════════════════════════════
const ai = {
  /**
   * Enhance raw experience notes into bullet points.
   * @param {object} payload - { title, company, raw_notes, tone? }
   * @returns {Promise<string[]>} - array of bullet strings
   */
  async enhanceBullets(payload) {
    const data = await post("/ai/enhance-bullets", payload);
    return data.bullets;
  },

  /**
   * Generate a professional summary paragraph.
   * @param {object} payload - { expertise, career_goal?, extra_context?, experience_titles?, tone? }
   * @returns {Promise<string>}
   */
  async generateSummary(payload) {
    const data = await post("/ai/generate-summary", payload);
    return data.summary;
  },

  /**
   * Run the full generation pipeline on a saved CV.
   * @param {number} cvId
   * @returns {Promise<{ cv_id, message, ats_score }>}
   */
  generateCV: (cvId) => post("/ai/generate", { cv_id: cvId }),
};


// ══════════════════════════════════════════════════════════════════
// EXPORT
// ══════════════════════════════════════════════════════════════════
const exportCV = {
  /**
   * Download a CV as PDF.
   * Triggers a browser download rather than returning data.
   * @param {number} cvId
   * @param {string} filename - suggested download name
   */
  async downloadPDF(cvId, filename = "resume.pdf") {
    const res = await fetch(`${BASE_URL}/export/cv/${cvId}/pdf`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token.get()}` },
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "PDF export failed");
    }

    const blob = await res.blob();
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};


// ══════════════════════════════════════════════════════════════════
// EXPORT DEFAULT
// ══════════════════════════════════════════════════════════════════
const api = { auth, users, cvs, ai, export: exportCV, token };

export default api;
