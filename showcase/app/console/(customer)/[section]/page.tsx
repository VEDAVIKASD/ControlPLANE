"use client";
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
    default:
      return notFound();
  }
}
