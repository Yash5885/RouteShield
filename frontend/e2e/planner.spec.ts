import {expect, test} from '@playwright/test'

test('loads the full demo, changes a route and layer, and opens a checkpoint',async({page})=>{
  const forecasts:string[]=[]
  page.on('request',request=>{if(request.url().includes('/weather/'))forecasts.push(request.url())})
  await page.goto('/')
  await expect(page.getByText('Route 3 recommended')).toBeVisible()
  await expect(page.getByRole('button',{name:/Route 2.*No Travel/})).toBeVisible()
  const map=page.getByRole('region',{name:'Interactive route map'})
  await expect(map.locator('canvas')).toBeVisible()
  await expect.poll(async()=>(await map.locator('canvas').boundingBox())?.height ?? 0).toBeGreaterThan(350)
  const alternative=page.getByRole('button',{name:/Route 1.*I-70/})
  await alternative.click()
  await expect(alternative).toHaveAttribute('aria-pressed','true')
  await page.getByRole('combobox',{name:'Inspect a checkpoint'}).selectOption('3')
  await expect(page.getByRole('region',{name:'Checkpoint details'})).toContainText(/load triggers Severe/)
  await page.getByRole('button',{name:'Close checkpoint details'}).click()
  await page.getByRole('combobox',{name:'Timeline weather layer'}).selectOption('snow')
  const slider=page.getByRole('slider',{name:'Forecast hour'})
  await expect(slider).toBeEnabled()
  await slider.fill('24')
  await expect(page.locator('.hour-tag')).toHaveText('+24h')
  await page.getByRole('button',{name:'Play forecast'}).click()
  await expect(page.locator('.hour-tag')).toHaveText('+25h')
  await page.getByRole('button',{name:'Pause forecast'}).click()
  expect(forecasts).toHaveLength(1)
  await page.getByRole('link',{name:'Risk Insights'}).click()
  await expect(page.getByRole('heading',{name:'Checkpoint manifest'})).toBeVisible()
})

test('mobile planner keeps controls inside the viewport and switches themes',async({page})=>{
  await page.setViewportSize({width:390,height:844})
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Trip setup'})).toBeVisible()
  await page.getByRole('button',{name:'Swap origin and destination'}).click()
  await expect(page.getByRole('combobox',{name:'Origin',exact:true})).toHaveValue('Grand Junction, CO')
  await page.getByRole('button',{name:'Switch to light mode'}).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
  await page.getByRole('button',{name:'Hide trip setup'}).click()
  await expect(page.getByRole('heading',{name:'Trip setup'})).toBeHidden()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('analysis error can be dismissed and the demo retried',async({page})=>{
  await page.route('**/api/v1/trips/analyze/', route=>route.fulfill({status:503,json:{
    error:{code:'analysis_busy',message:'The analysis queue is full. Try again in a moment.'},
  }}),{times:1})
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('The analysis queue is full')
  await page.getByRole('button',{name:'Dismiss analysis error'}).click()
  await page.getByRole('button',{name:'Try demo route',exact:true}).click()
  await expect(page.getByText('Route 3 recommended')).toBeVisible()
})

test('a slow automatic demo preserves the current draft',async({page})=>{
  let releaseDemo:()=>void = ()=>{}
  const gate=new Promise<void>(resolve=>{releaseDemo=resolve})
  await page.route('**/api/v1/trips/analyze/',async route=>{
    await gate
    await route.continue()
  },{times:1})
  try {
    await page.goto('/')
    const origin=page.getByRole('combobox',{name:'Origin',exact:true})
    await origin.fill('Chicago, IL')
    releaseDemo()
    await expect(page.getByText('Route 3 recommended')).toBeVisible({timeout:15_000})
    await expect(origin).toHaveValue('Chicago, IL')
  } finally {
    releaseDemo()
  }
})
