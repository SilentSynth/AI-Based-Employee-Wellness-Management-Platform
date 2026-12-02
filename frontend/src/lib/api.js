const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export function getAuthToken() {
  if (typeof window !== "undefined") {
    return (
      localStorage.getItem("wellness_token") ||
      localStorage.getItem("token") ||
      localStorage.getItem("access_token")
    );
  }
  return null;
}

export function setAuthToken(token) {
  if (typeof window !== "undefined") {
    localStorage.setItem("wellness_token", token);
    localStorage.setItem("token", token);
  }
}

export function removeAuthToken() {
  if (typeof window !== "undefined") {
    localStorage.removeItem("wellness_token");
    localStorage.removeItem("wellness_user");
    localStorage.removeItem("user");
    localStorage.removeItem("token");
    localStorage.removeItem("access_token");

    // Clear any potential session cookies
    try {
      document.cookie.split(";").forEach((cookie) => {
        const eqPos = cookie.indexOf("=");
        const name = eqPos > -1 ? cookie.substring(0, eqPos).trim() : cookie.trim();
        document.cookie = `${name}=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/`;
      });
    } catch (e) {
      console.warn("Could not clear cookies:", e);
    }
  }
}

export const getCurrentUser = () => {
  if (typeof window === "undefined") {
    return null;
  }

  try {
    const userStr =
      localStorage.getItem("user") || localStorage.getItem("wellness_user");

    if (!userStr || userStr === "undefined" || userStr === "null") {
      return null;
    }

    return JSON.parse(userStr);
  } catch (error) {
    console.error("Corrupted user data found. Clearing localStorage.", error);
    localStorage.removeItem("user");
    localStorage.removeItem("wellness_user");
    return null;
  }
};

export function setCurrentUser(user) {
  if (typeof window !== "undefined") {
    localStorage.setItem("wellness_user", JSON.stringify(user));
    localStorage.setItem("user", JSON.stringify(user));
  }
}

export async function apiRequest(endpoint, options = {}) {
  const token = getAuthToken();
  const headers = {
    ...(options.headers || {}),
  };

  if (token && !headers["Authorization"]) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  // If body is not FormData, default to application/json
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map(item => `${item.loc?.slice(1).join(".") || "Input"}: ${item.msg}`).join("; ")
      : data.detail;
    throw new Error(detail || "An error occurred with the request.");
  }

  return data;
}

export const authApi = {
  register: (email, password, role = "employee") =>
    apiRequest("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, role }),
    }),
  login: (email, password) =>
    apiRequest("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  getProfile: () => apiRequest("/auth/me"),
  deleteAccount: (password) => apiRequest("/auth/me", {
    method: "DELETE",
    body: JSON.stringify({ password }),
  }),
};

export const checkinApi = {
  submitText: (text) =>
    apiRequest("/checkin/text", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  uploadFile: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest("/checkin/upload", {
      method: "POST",
      body: formData,
    });
  },
  deleteHistory: () => apiRequest("/checkin/history", { method: "DELETE" }),
};

export const analyticsApi = {
  getEmotionReport: () => apiRequest("/analytics/emotion-report"),
};

/**
 * Download the insights export as an .xlsx file.
 * Calls GET /api/v1/insights/export, receives the file blob,
 * and triggers an automatic browser download as MoodMentor_Insights.xlsx.
 */
export async function downloadInsightsExport() {
  const token = getAuthToken();
  const headers = {};
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}/insights/export`, {
    method: "GET",
    headers,
  });

  if (!response.ok) {
    const errData = await response.json().catch(() => ({}));
    throw new Error(errData.detail || "Failed to download insights report.");
  }

  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "MoodMentor_Insights.xlsx";
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

export async function downloadJournalExport(filters, format) {
  const response = await fetch(`${API_BASE_URL}/journal/export`, {
    method: "POST",
    headers: { Authorization:`Bearer ${getAuthToken()}`, "Content-Type":"application/json" },
    body:JSON.stringify({...filters, format}),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : "Could not export these journal entries.");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a"); link.href=url; link.download=`MoodMentor_Journal.${format}`;
  document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
}
