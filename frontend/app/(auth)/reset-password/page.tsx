import { AuthForm } from "@/components/auth-form";

export const metadata = { title: "Reset your password" };

export default function ResetPasswordPage() {
  return <AuthForm key="reset" mode="reset" />;
}
