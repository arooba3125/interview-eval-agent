import { defineConfig } from "vite"; // load defineConfig from Vite, the website build tool
import react from "@vitejs/plugin-react"; // load react from @vitejs/plugin-react

export default defineConfig({ // the settings of Vite, the tool that builds the frontend
  plugins: [react()], // use React
  server: { proxy: { "/api": "http://localhost:8000" } }, // pass requests that start with /api to the backend on port 8000
}); // end of this part
