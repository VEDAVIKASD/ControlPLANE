"use client";

import dynamic from "next/dynamic";

// Fixture timestamps are relative to the visitor's clock.
const Demo = dynamic(() => import("@/components/console/ConsoleApp").then(m => m.ConsoleApp), {
  ssr: false,
  loading: () => <p role="status">Loading synthetic examples…</p>,
});

export default function DemoPage() {
  return <Demo syntheticOnly />;
}
