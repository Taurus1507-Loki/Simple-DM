"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { useSession } from "@/components/session";
import { Alert, Button, Field, Input } from "@/components/ui";
import { post } from "@/lib/api";

const schema = z.object({
  full_name: z.string().trim().min(1, "Tell us your name").max(120),
  email: z.email("Enter a valid email"),
  password: z.string().min(10, "Use at least 10 characters").max(128),
  accept: z.literal(true, { error: "Please accept the terms to continue" }),
});
type Form = z.infer<typeof schema>;

export default function RegisterPage() {
  const router = useRouter();
  const { refresh } = useSession();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<Form>({ resolver: zodResolver(schema) });

  const onSubmit = async (form: Form) => {
    setError(null);
    const values = { full_name: form.full_name, email: form.email, password: form.password };
    try {
      const res = await post<{ dev_verification_url: string | null }>("/api/v1/auth/register", values);
      if (res.dev_verification_url) sessionStorage.setItem("dev_verification_url", res.dev_verification_url);
      await refresh();
      router.push("/app/onboarding");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Registration failed");
    }
  };

  return (
    <>
      <h1 className="text-xl font-semibold">Create your free account</h1>
      <p className="mt-1 text-sm text-muted">No card needed. 300 DMs a month on the Free plan.</p>
      <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
        {error && <Alert tone="error">{error}</Alert>}
        <Field label="Your name" htmlFor="full_name" error={formState.errors.full_name?.message}>
          <Input id="full_name" autoComplete="name" {...register("full_name")} />
        </Field>
        <Field label="Email" htmlFor="email" error={formState.errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={formState.errors.password?.message} hint="At least 10 characters">
          <Input id="password" type="password" autoComplete="new-password" {...register("password")} />
        </Field>
        <div>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" {...register("accept")} />
            <span>
              I agree to the <Link href="/terms" className="text-brand underline">Terms</Link> and{" "}
              <Link href="/privacy" className="text-brand underline">Privacy policy</Link>.
            </span>
          </label>
          {formState.errors.accept && <p className="mt-1 text-xs text-red-600" role="alert">{formState.errors.accept.message}</p>}
        </div>
        <Button type="submit" className="w-full" loading={formState.isSubmitting}>Create account</Button>
      </form>
      <p className="mt-6 text-center text-sm text-muted">
        Already have an account? <Link href="/login" className="font-medium text-brand hover:underline">Log in</Link>
      </p>
    </>
  );
}
