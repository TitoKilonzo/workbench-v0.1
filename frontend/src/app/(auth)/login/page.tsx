import type { Metadata } from "next";
import AuthForm from "@/components/site/AuthForm";

export const metadata: Metadata = { title: "Sign in" };

export default function Page() {
  return <AuthForm mode="login" />;
}
