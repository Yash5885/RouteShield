import {lazy, Suspense, useCallback, useEffect, useRef, useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {MotionConfig, motion} from 'motion/react'
import {Activity, AlertCircle, ArrowUpRight, CircleHelp, CloudSun, FlaskConical, Globe2, LoaderCircle, Map, Moon, PanelLeftClose, PanelLeftOpen, Sun, X} from 'lucide-react'
import {analyze, getHealth, getTimeline, type TripInput} from './api'
import {Comparison} from './Comparison'
import {Forecast} from './Forecast'
import {dateTime} from './format'
import {Planner} from './Planner'
import {layers, type Analysis, type Layer} from './types'
const RouteMap = lazy(()=>import('./RouteMap').then(module=>({default:module.RouteMap})))
const Insights = lazy(()=>import('./Insights').then(module=>({default:module.Insights})))

export default function App() {
  const [view,setView] = useState<'planner'|'insights'>(window.location.hash==='#insights'?'insights':'planner')
  const [light,setLight] = useState(()=>localStorage.getItem('rs-theme')==='light')
  const [collapsed,setCollapsed] = useState(false)
  const [trip,setTrip] = useState<Analysis|null>(null)
  const [analysisId,setAnalysisId] = useState<string|null>(null)
  const [selected,setSelected] = useState<string|null>(null)
  const [hovered,setHovered] = useState<string|null>(null)
  const [hour,setHour] = useState(0)
  const [layer,setLayer] = useState<Layer>('risk')
  const [playing,setPlaying] = useState(false)
  const [speed,setSpeed] = useState(1)
  const [stage,setStage] = useState('')
  const [error,setError] = useState('')
  const [details,setDetails] = useState(false)
  const activeRequest = useRef<AbortController|null>(null)
  const health=useQuery({queryKey:['health'],queryFn:({signal})=>getHealth(signal),staleTime:60_000,retry:1})
  const timeline=useQuery({queryKey:['timeline',analysisId],queryFn:({signal})=>getTimeline(analysisId!,signal),
    enabled:!!analysisId,staleTime:Infinity,retry:1})
  const selectedRoute=trip?.routes.find(route=>route.id===selected)
  const canPlay=!!timeline.data?.samples.some(sample=>sample.hours.some(frame=>frame.some(value=>value!==null)))
  const hasValues=!!timeline.data?.samples.some(sample=>sample.hours[hour]?.[layers[layer].index]!=null)

  const start=useCallback(async(input:TripInput)=>{
    activeRequest.current?.abort()
    const controller=new AbortController()
    activeRequest.current=controller
    setError('')
    try {
      const {result,id}=await analyze(input,controller.signal,step=>{if(!controller.signal.aborted)setStage(step)})
      if(controller.signal.aborted)return
      setTrip(result);setAnalysisId(id)
      setSelected(result.recommendation.route_id ?? result.recommendation.fastest_id)
      setHovered(null);setHour(0);setPlaying(false)
    } catch(cause) {
      if(!controller.signal.aborted)setError(cause instanceof Error?cause.message:'The trip analysis failed.')
    } finally {
      if(!controller.signal.aborted)setStage('')
    }
  },[])
  const demo=useCallback(()=>{void start({mode:'demo'})},[start])

  useEffect(()=>{demo();return ()=>activeRequest.current?.abort()},[demo])
  useEffect(()=>{
    document.documentElement.dataset.theme=light?'light':'dark'
    localStorage.setItem('rs-theme',light?'light':'dark')
  },[light])
  useEffect(()=>{
    const onHash=()=>setView(window.location.hash==='#insights'?'insights':'planner')
    window.addEventListener('hashchange',onHash)
    return ()=>window.removeEventListener('hashchange',onHash)
  },[])
  const navigate=(target:'planner'|'insights')=>{
    window.location.hash=target==='insights'?'insights':'planner'
    setView(target)
  }

  return <MotionConfig reducedMotion="user">
    <header className="topbar"><a href="#planner" aria-label="RouteShield home" className="brand">
      <img src="/shield.svg" alt="" width="35" height="35"/><span>Route<span>Shield</span><small>WEATHER INTELLIGENCE</small></span></a>
      <nav className="nav" aria-label="Workspace">
        <a href="#planner" aria-current={view==='planner'?'page':undefined}><Map size={15}/> Route Planner</a>
        <a href="#insights" aria-current={view==='insights'?'page':undefined}><Activity size={15}/> Risk Insights</a>
      </nav>
      <div className="nav-end">
        <button type="button" className="source-button" aria-expanded={details} onClick={()=>setDetails(old=>!old)}>
          <i className={`small-dot ${trip?.mode==='live' && trip.forecast_retrieved_at?'live-dot':''}`}/>
          <span>{trip?.mode==='live'?'Live data':'Demo data'}</span>
          {trip?.mode==='live' && <span className="freshness">{trip.forecast_retrieved_at ?
            `${Math.max(0,Math.floor((Date.now()-Date.parse(trip.forecast_retrieved_at))/60000))}m old` : 'Forecast unavailable'}</span>}
          <CircleHelp size={13}/>
        </button>
        <button type="button" className="icon-button theme-button" title={light?'Switch to dark mode':'Switch to light mode'}
          aria-label={light?'Switch to dark mode':'Switch to light mode'} onClick={()=>setLight(old=>!old)}>{light?<Moon size={17}/>:<Sun size={17}/>}</button>
      </div>
      {details && <div className="source-menu">
        <strong>Data sources</strong>
        <p><span>Routing</span>{trip?.providers.routing??'Waiting for analysis'}</p>
        <p><span>Forecast</span>{trip?.providers.weather??'Waiting for analysis'}</p>
        <p><span>Retrieved</span>{trip?.forecast_retrieved_at?dateTime(trip.forecast_retrieved_at,trip.timezone):trip?.mode==='demo'?'Demo fixture':'Unavailable'}</p>
        <p><span>Live routing</span>{health.data?.live_configured?'Configured':health.isError?'API unavailable':'HeiGIT key required'}</p>
      </div>}
    </header>
    <main className="workspace">
      <motion.div className="page-title" initial={{opacity:0,y:4}} animate={{opacity:1,y:0}} transition={{duration:.24}}>
        <div><div className="workspace-label"><span/><span>{view==='planner'?'DISPATCH WORKSPACE':'DISPATCH ANALYTICS'}</span></div>
          <h1>{view==='planner'?'Route Planner':'Risk Insights'}</h1>
          <p>{view==='planner'?'Compare weather along the route before you dispatch.':'Review what drove the recommendation and inspect individual checkpoints.'}</p></div>
        <div className="page-actions">
          {view==='planner' && <button type="button" className="icon-button panel-toggle" title={collapsed?'Show trip setup':'Hide trip setup'}
            aria-label={collapsed?'Show trip setup':'Hide trip setup'} aria-expanded={!collapsed} onClick={()=>setCollapsed(old=>!old)}>
            {collapsed?<PanelLeftOpen size={17}/>:<PanelLeftClose size={17}/>}
          </button>}
          <button type="button" className="secondary-button" disabled={!!stage} onClick={()=>{navigate('planner');demo()}}><FlaskConical size={15}/> Try demo route <ArrowUpRight size={13}/></button>
        </div>
      </motion.div>
      {error && <div className="notice error-notice" role="alert"><AlertCircle size={17}/><div><strong>Analysis could not finish</strong><p>{error}</p>
        {trip && <p>The previous {trip.mode} analysis is still on screen.</p>}</div>
        <button className="icon-button" type="button" aria-label="Dismiss analysis error" onClick={()=>setError('')}><X size={16}/></button></div>}
      {trip?.warnings.length ? <div className="notice" role="status"><AlertCircle size={16}/><div>{trip.warnings.map(warning=><p key={warning}>{warning}</p>)}</div></div>:null}
      {view==='planner' ? <div className={`dashboard ${collapsed?'collapsed':''}`}>
        <div className="planner-column" hidden={collapsed}><Planner analysis={trip} busy={!!stage} liveReady={!!health.data?.live_configured}
          submit={input=>void start(input)} demo={demo}/></div>
        <div className="operations">
          <div className="map-wrap">
            <Suspense fallback={<div className="panel map-panel map-loading"><LoaderCircle size={20}/> Loading map…</div>}>
              <RouteMap trip={trip} weather={timeline.data??null} selected={selected} hovered={hovered} onHover={setHovered}
                onSelect={setSelected} hour={hour} layer={layer} setLayer={setLayer} light={light}/>
            </Suspense>
            {stage && <div className="stage" role="status"><LoaderCircle size={16}/><div><strong>{stage}</strong><span>Analyzing the route corridor</span></div></div>}
          </div>
          <Forecast reference={timeline.data?.reference??trip?.forecast_reference??null} zone={trip?.timezone??'UTC'}
            hour={hour} setHour={setHour} playing={playing} setPlaying={setPlaying} speed={speed} setSpeed={setSpeed}
            layer={layer} setLayer={setLayer} available={canPlay} hasValues={hasValues}/>
          {timeline.isError && <div className="notice"><AlertCircle size={16}/><p>Could not load the corridor forecast.</p>
            <button className="text-button" onClick={()=>void timeline.refetch()}>Retry forecast</button></div>}
        </div>
        <Comparison analysis={trip} selected={selected} hovered={hovered} onSelect={setSelected} onHover={setHovered} busy={!!stage}/>
      </div> : <Suspense fallback={<div className="panel insights-empty">Loading risk insights…</div>}>
        <Insights trip={trip} route={selectedRoute} choose={setSelected} back={()=>navigate('planner')}/>
      </Suspense>}
      <footer className="statusbar"><div><Globe2 size={14}/> <span>OpenStreetMap</span><span>·</span>
        {trip?.mode==='live'?<><a href="https://openrouteservice.org/" target="_blank" rel="noreferrer">© openrouteservice by HeiGIT</a><span>·</span>
          {trip.providers.weather.includes('Open-Meteo') && <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>}
          {trip.providers.weather.includes('NDFD') && <a href="https://digital.weather.gov/xml/" target="_blank" rel="noreferrer">NOAA/NWS NDFD</a>}
          {!trip.forecast_retrieved_at && <span>Forecast unavailable</span>}</>:
          <><a href="https://project-osrm.org/" target="_blank" rel="noreferrer">OSRM route fixtures</a><span>·</span><span>Synthetic demo forecast</span></>}</div>
        <div><CloudSun size={14}/><span>Decision-support demonstration. Use certified truck navigation for dispatch.</span></div></footer>
    </main>
  </MotionConfig>
}
