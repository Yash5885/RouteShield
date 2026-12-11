import {defineConfig} from '@playwright/test'

export default defineConfig({
  testDir:'e2e',
  workers:1,
  timeout:45_000,
  use:{
    baseURL:'http://127.0.0.1:5173',
    trace:'retain-on-failure',
    channel:process.env.E2E_EDGE==='1'?'msedge':undefined,
    launchOptions:{args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']},
  },
  webServer:process.env.E2E_REUSE_SERVERS==='1' ? undefined : [
    {command:'python manage.py runserver 127.0.0.1:8000 --noreload', cwd:'../backend',
      url:'http://127.0.0.1:8000/api/v1/health/', reuseExistingServer:!process.env.CI},
    {command:'npm run dev -- --host 127.0.0.1 --strictPort',url:'http://127.0.0.1:5173',
      reuseExistingServer:!process.env.CI},
  ],
})
