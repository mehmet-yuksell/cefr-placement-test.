import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { VerifyView } from "@/components/verify/VerifyView";
import { DEFAULT_LANG, isLang, translate, type Lang } from "@/i18n/core";
import { fetchVerified } from "@/lib/verify";

export const dynamic = "force-dynamic";

interface PageProps {
  params: Promise<{ shareId: string }>;
  searchParams: Promise<{ lang?: string }>;
}

async function resolve(props: PageProps): Promise<{ shareId: string; lang: Lang }> {
  const [{ shareId }, { lang }] = await Promise.all([props.params, props.searchParams]);
  return { shareId, lang: isLang(lang) ? lang : DEFAULT_LANG };
}

export async function generateMetadata(props: PageProps): Promise<Metadata> {
  const { shareId, lang } = await resolve(props);
  const data = await fetchVerified(shareId, lang);
  if (data === null) return { title: "404", robots: { index: false } };
  const title = `${data.level} · ${data.level_group}`;
  const description = `${translate(lang, "verify_title")} · ${translate(lang, "og_estimate")}`;
  // The OpenGraph image comes from ./opengraph-image.tsx (file convention).
  return { title, description, robots: { index: false }, openGraph: { title, description, type: "website" } };
}

export default async function VerifyPage(props: PageProps) {
  const { shareId, lang } = await resolve(props);
  const data = await fetchVerified(shareId, lang);
  if (data === null) notFound();
  return <VerifyView data={data} lang={lang} shareId={shareId} />;
}
