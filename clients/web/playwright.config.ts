import {defineConfig} from "@playwright/test"
export default defineConfig({testDir:"e2e",workers:1,timeout:90000,
 use:{baseURL:process.env.STUDIO_WEB_URL || "http://127.0.0.1:4310",channel:"chrome",viewport:{width:1440,height:910}}})
