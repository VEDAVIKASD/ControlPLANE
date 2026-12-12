"use client";
import { Team, SettingsPage } from "@/customer/team";
import { Keys, Integration } from "@/customer/credentials";
import { Playground } from "@/customer/play";
import { Reference } from "@/customer/reference";
import { notFound, useParams } from "next/navigation";
import { Explorer } from "@/customer/events";
import { Policies } from "@/customer/policy";
import { Summary } from "@/customer/overview";
export default function Page() {
  const { section } = useParams<{ section: string }>();
  switch (section) {
    case "events":
    case "receipts":
    case "reviews":
      return <Explorer key={section} mode={section} />;
    case "policies":
      return <Policies />;
    case "usage":
      return <Summary usage />;
    case "api-keys":
      return <Keys />;
    case "integrations":
      return <Integration />;
    case "playground":
      return <Playground />;
    case "api-reference":
      return <Reference />;
    case "settings":
      return <SettingsPage />;
    case "team":
      return <Team />;
    default:
      return notFound();
  }
}
