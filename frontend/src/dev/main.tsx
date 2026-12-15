import { createRoot } from "react-dom/client";
import "../styles.css";
import { applyTheme, resolveTheme, storedTheme } from "../lib/theme";
import PoolStatus from "./PoolStatus.tsx";   // explicit: on a case-insensitive disk "./PoolStatus" finds poolStatus.ts first

// Lv4b development view (dev.html; see poolStatus.ts). The theme follows the choice the app's sun / moon button stored, else the system
// setting, as index.html does. No StrictMode: its doubled effects in development would send two requests on load instead of one.
applyTheme(resolveTheme(storedTheme(), typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: light)").matches));
createRoot(document.getElementById("root")!).render(<PoolStatus />);
