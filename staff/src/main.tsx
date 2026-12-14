import { createRoot } from "react-dom/client";
import "./reset.css";
import "../../showcase/customer/theme.css";
import "./ops.css";
import Operations from "./operations";

createRoot(document.getElementById("root")!).render(<Operations />);
