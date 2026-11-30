// TASLAK: Bu KVKK aydınlatma metni bir taslaktır ve yayından önce hukuki kontrol gerektirir
// (metin ve yer tutucular: src/i18n/privacy.ts).
import type { Metadata } from "next";

import { PrivacyView } from "@/components/privacy/PrivacyView";
import { privacy } from "@/i18n/privacy";

export const metadata: Metadata = {
  title: privacy.tr.title,
  alternates: { languages: { en: "/privacy" } },
};

export default function GizlilikPage() {
  return <PrivacyView lang="tr" />;
}
