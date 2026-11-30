// DRAFT: this privacy notice is a draft and needs legal review before publication
// (text and placeholders: src/i18n/privacy.ts).
import type { Metadata } from "next";

import { PrivacyView } from "@/components/privacy/PrivacyView";
import { privacy } from "@/i18n/privacy";

export const metadata: Metadata = {
  title: privacy.en.title,
  alternates: { languages: { tr: "/gizlilik" } },
};

export default function PrivacyPage() {
  return <PrivacyView lang="en" />;
}
