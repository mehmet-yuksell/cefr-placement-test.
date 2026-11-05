"use client";

import { CefrLadder, Faq, Features, Hero, HowItWorks, Stats } from "@/components/landing/Sections";
import { StartCard } from "@/components/landing/StartCard";
import { Footer, TopBar } from "@/components/TopBar";
import testConfig from "@/lib/test-config.json";

export default function LandingPage() {
  return (
    <>
      <TopBar />
      <main id="main">
        <Hero />
        <StartCard />
        <Stats length={testConfig.testLength} />
        <HowItWorks />
        <Features />
        <CefrLadder />
        <Faq />
      </main>
      <Footer />
    </>
  );
}
