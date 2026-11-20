import { redirect } from "next/navigation";

type LoginVerifyPageProps = {
  searchParams: Promise<{ next?: string }>;
};

export default async function LoginVerifyPage({ searchParams }: LoginVerifyPageProps) {
  const { next } = await searchParams;
  const destination = next?.startsWith("/") && !next.startsWith("//") ? next : "/profile";
  redirect(`/login?next=${encodeURIComponent(destination)}`);
}
