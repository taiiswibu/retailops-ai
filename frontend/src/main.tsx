import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { App } from "./App"
import "./styles.css"
import "./ui/design-system.css"
import "./storefront.css"
import "./backoffice.css"

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>)
