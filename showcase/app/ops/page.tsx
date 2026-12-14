import Operations from "./operations";
import "@/customer/theme.css";
import "./ops.css";

export const metadata = {
  title: "Staff operations · ControlPlane",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <Operations />;
}
