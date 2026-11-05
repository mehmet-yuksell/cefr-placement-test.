"use client";

import { TestRunner } from "@/components/test/TestRunner";
import { TopBar } from "@/components/TopBar";

export default function TestPage() {
  return (
    <>
      <TopBar />
      <main id="main" className="mt-4">
        <TestRunner />
      </main>
    </>
  );
}
