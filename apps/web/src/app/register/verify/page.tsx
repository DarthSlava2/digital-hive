import { redirect } from "next/navigation";

type RegisterVerifyPageProps = {
  searchParams: Promise<{ next?: string }>;
};

export default async function RegisterVerifyPage({ searchParams }: RegisterVerifyPageProps) {
  const { next } = await searchParams;
  const destination = next?.startsWith("/") && !next.startsWith("//") ? next : "/profile";
  redirect(`/register?next=${encodeURIComponent(destination)}`);
}
