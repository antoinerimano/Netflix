// userApi.js
import http from "./http";
import i18n from "../i18n";

// ---------- User + Account ----------
export const fetchUserData = async (userId) => {
  const userResponse = await http.get(`/users/${encodeURIComponent(userId)}/`);
  const user = userResponse.data;

  const profilesResponse = await http.get(`/users/${encodeURIComponent(userId)}/profiles/`);
  const paymentHistoryResponse = await http.get(`/users/${encodeURIComponent(userId)}/payment_history/`);

  return {
    ...user,
    profiles: profilesResponse.data,
    paymentHistory: paymentHistoryResponse.data,
  };
};

export const fetchUserProfiles = async (userId) => {
  const res = await http.get(`/users/${encodeURIComponent(userId)}/profiles/`);
  return res.data;
};

export const fetchUserProfile = async (userId, profileId) => {
  const res = await http.get(
    `/users/${encodeURIComponent(userId)}/profiles/${encodeURIComponent(profileId)}/`
  );
  return res.data;
};

// ---------- Profiles CRUD ----------
export const updateProfile = async (userId, profileId, updatedProfile) => {
  const res = await http.put(
    `/users/${encodeURIComponent(userId)}/profiles/${encodeURIComponent(profileId)}/`,
    updatedProfile
  );
  return res.data;
};

/** Partial update: only the fields given (e.g. { appearance }) */
export const patchProfile = async (userId, profileId, fields) => {
  const res = await http.patch(
    `/users/${encodeURIComponent(userId)}/profiles/${encodeURIComponent(profileId)}/`,
    fields
  );
  return res.data;
};

export const createProfile = async (userId, newProfile) => {
  const res = await http.post(`/users/${encodeURIComponent(userId)}/profiles/`, newProfile);
  return res.data;
};

export const deleteProfile = async (userId, profileId) => {
  const res = await http.delete(
    `/users/${encodeURIComponent(userId)}/profiles/${encodeURIComponent(profileId)}/`
  );
  return res.data;
};

// Mark profile active (your backend uses PATCH for this)
export const setCurrentProfile = async (userId, profileId) => {
  const res = await http.patch(
    `/users/${encodeURIComponent(userId)}/profiles/${encodeURIComponent(profileId)}/`,
    { is_active: true }
  );
  return res.data;
};

// ---------- Subscription ----------
export const fetchUserSubscriptionStatus = async (userId) => {
  try {
    const res = await http.get(`/users/${encodeURIComponent(userId)}/subscriptions/`);

    const isSubscribed = Array.isArray(res.data) && res.data.some(
      (sub) => sub.plan_type === "Premium" && sub.status === "Active"
    );

    return { subscribed: isSubscribed };
  } catch (error) {
    console.error("Error fetching subscription status:", error?.response?.data || error.message);
    return { subscribed: false };
  }
};

// ---------- Auth ----------
export const loginUser = async (email, password) => {
  const res = await http.post(`/users/login/`, { email, password });
  return res.data;
};

export const registerUser = async (name, email, password, monthlyEmail = false) => {
  try {
    const res = await http.post(`/users/register/`, { name, email, password, monthly_email: monthlyEmail });
    return res.data;
  } catch (error) {
    const data = error?.response?.data;
    const status = error?.response?.status;

    // code: what happened (stable); error: the server's sentence, in the user's language
    const fail = (code, message) => Object.assign(new Error(message || code), { code });
    if (status === 400 && (data?.code === "email_taken" || data?.error === "This email is already registered")) {
      throw fail("email_taken", data.error);
    }
    // the server's own reason (password too short / too common...), else a generic one
    if (status === 400 && typeof data?.error === "string") throw fail("server_reason", data.error);
    throw fail("register_failed");
  }
};

// ---------- Password reset ----------
export const requestPasswordReset = async (email) => {
  const res = await http.post(`/password-reset/`, { email });
  return res.data;
};

export const confirmPasswordReset = async (uid, token, newPassword) => {
  const res = await http.post(`/password-reset-confirm/`, {
    uid,
    token,
    new_password: newPassword,
  });
  return res.data;
};

// ---------- Email change ----------
export const requestEmailChange = async (userId, newEmail) => {
  try {
    const res = await http.post(
      `/users/${encodeURIComponent(userId)}/request-email-change/`,
      { new_email: newEmail }
    );
    return res.data;
  } catch (error) {
    console.error("Error requesting email change:", error?.response?.data || error.message);
    if (error?.response) {
      return { error: error.response.data?.error || i18n.t("common:errors.generic") };
    }
    return { error: i18n.t("common:errors.offline") };
  }
};

export const confirmEmailChange = async (userId, token) => {
  const res = await http.post(
    `/users/${encodeURIComponent(userId)}/confirm-email-change/`,
    { token: decodeURIComponent(token) }
  );
  return res.data;
};

/** Account page: the user + their profiles (in parallel; no subscription / payment history) */
export const fetchAccount = async (userId) => {
  const id = encodeURIComponent(userId);
  const [user, profiles] = await Promise.all([http.get(`/users/${id}/`), http.get(`/users/${id}/profiles/`)]);
  return { ...user.data, profiles: profiles.data };
};

/** The monthly email (backend reco/campaigns.py): on / off, from the account page */
export const setMonthlyEmail = async (userId, on) => {
  const res = await http.patch(`/users/${encodeURIComponent(userId)}/`, { monthly_email: on });
  return res.data;
};

/** The "Unsubscribe" link of the monthly email: works signed out */
export const changeMailSubscription = async (token, subscribe) => {
  const res = await http.post(`/mail/unsubscribe/${encodeURIComponent(token)}/`, { subscribe });
  return res.data;
};
