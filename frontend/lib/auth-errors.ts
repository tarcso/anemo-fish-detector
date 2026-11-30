import { FirebaseError } from "firebase/app";

const messages: Record<string, string> = {
  "auth/invalid-api-key": "Firebase Authentication is misconfigured. Check the frontend Firebase API key and restart the app.",
  "auth/email-already-in-use": "An account already uses this email address. Sign in or reset your password.",
  "auth/invalid-credential": "The email or password is incorrect.",
  "auth/wrong-password": "The email or password is incorrect.",
  "auth/user-not-found": "The email or password is incorrect.",
  "auth/invalid-email": "Enter a valid email address.",
  "auth/user-disabled": "This account is disabled.",
  "auth/weak-password": "Use a stronger password that meets the project’s password policy.",
  "auth/password-does-not-meet-requirements": "Use a stronger password that meets the project’s password policy.",
  "auth/operation-not-allowed": "Email and password authentication is unavailable for this project.",
  "auth/too-many-requests": "Too many attempts. Wait a moment and try again.",
  "auth/network-request-failed": "Couldn’t reach Firebase. Check your connection and try again.",
};

export function authErrorMessage(error: unknown) {
  if (error instanceof FirebaseError && messages[error.code]) return messages[error.code];
  return "Something went wrong. Please try again.";
}
