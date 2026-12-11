import {useEffect, useRef, useState} from 'react'
import {motion, useReducedMotion} from 'motion/react'
import maplibregl, {type Map, type StyleSpecification} from 'maplibre-gl'
import {AlertCircle, CircleDot, CloudRain, Crosshair, Flag, Layers3, MapPin, Maximize, Minimize, Minus, Plus, Thermometer, Wind, X, Snowflake} from 'lucide-react'
import {LayerSelect} from './Forecast'
import {dateTime, number} from './format'
import {addLayers, baseStyle, heatColors, loadSelection, loadTrip, loadWeather, routeBounds} from './mapLayers'
import {colors, layers, riskLabels, type Analysis, type Checkpoint, type Layer, type Timeline} from './types'
import 'maplibre-gl/dist/maplibre-gl.css'

export function RiskLegend() {
  return <div className="risk-legend"><div className="legend-title">ROUTE RISK <span>· At checkpoint ETA</span></div>
    <div className="legend-items">{riskLabels.map(label=><span key={label}><i style={{background:colors[label]}}/>{label}</span>)}</div>
  </div>
}

function CheckpointPanel({point,zone,close}:{point:Checkpoint;zone:string;close:()=>void}) {
  const metrics = [
    ['Temperature',point.weather.temperature_f,'°F',Thermometer],
    ['Wind',point.weather.wind_mph,' mph',Wind],
    ['Rain',point.weather.rain_in,' in/hr',CloudRain],
    ['Snow',point.weather.snow_in,' in/hr',Snowflake],
  ] as const
  return <motion.section className="checkpoint-panel" initial={{opacity:0,y:5}} animate={{opacity:1,y:0}} aria-label="Checkpoint details"
    onKeyDown={event=>{if(event.key==='Escape')close()}}>
    <div className="checkpoint-title"><div className="heading-icon"><CircleDot size={16}/></div>
      <div><h3>Checkpoint {point.index}</h3><p>{number(point.miles,1)} mi · ETA {dateTime(point.eta,zone)}</p></div>
      <button type="button" className="icon-button" autoFocus aria-label="Close checkpoint details" onClick={close}><X size={15}/></button>
    </div>
    <div className="checkpoint-risk" style={{color:colors[point.risk]}}><i style={{background:colors[point.risk]}}/>{point.risk} risk
      {point.known_no_travel && point.risk==='Unknown' && <strong>Known No Travel condition</strong>}</div>
    <dl className="checkpoint-metrics">{metrics.map(([name,value,unit,Icon])=><div key={name}>
      <dt><Icon size={13}/>{name}</dt><dd>{value===null?'—':`${number(value,name==='Rain'||name==='Snow'?2:1)}${unit}`}</dd>
    </div>)}</dl>
    <ul className="checkpoint-reasons">{point.reasons.map(reason=><li key={reason} className={reason===point.escalation?'escalation':''}>{reason}</li>)}</ul>
    <p className="checkpoint-stamp">{point.forecast_at ? `Forecast hour · ${dateTime(point.forecast_at,zone)}` : 'Forecast unavailable at arrival'}
      {point.forecast_provider && <><br/>{point.forecast_provider}{point.forecast_provider.includes('NDFD') && ' · 6h precipitation average'}</>}
    </p>
  </motion.section>
}

export function RouteMap({trip,weather,selected,hovered,onHover,onSelect,hour,layer,setLayer,light}:{
  trip:Analysis|null;weather:Timeline|null;selected:string|null;hovered:string|null;
  onHover:(id:string|null)=>void;onSelect:(id:string)=>void;hour:number;layer:Layer;setLayer:(layer:Layer)=>void;light:boolean;
}) {
  const canvas = useRef<HTMLDivElement>(null)
  const shell = useRef<HTMLDivElement>(null)
  const mapRef = useRef<Map|null>(null)
  const reduced = useReducedMotion()
  const [ready,setReady] = useState(0)
  const [mapError,setMapError] = useState('')
  const [baseOffline,setBaseOffline] = useState(false)
  const [full,setFull] = useState(false)
  const [showLayers,setShowLayers] = useState(false)
  const [showWeather,setShowWeather] = useState(true)
  const [showRisks,setShowRisks] = useState(true)
  const [showPoints,setShowPoints] = useState(true)
  const [checkpoint,setCheckpoint] = useState<number|null>(null)
  const [retry,setRetry] = useState(0)
  const current = useRef({onHover,onSelect})
  useEffect(()=>{current.current={onHover,onSelect}},[onHover,onSelect])

  useEffect(()=>{
    if (!canvas.current) return
    let map:Map
    try {
      map = new maplibregl.Map({
        container:canvas.current, style:baseStyle(false), center:[-106.65,39.35], zoom:6.15,
        attributionControl:{compact:true}, renderWorldCopies:true,
        maxPitch:0, dragRotate:false, pitchWithRotate:false, maxZoom:16,
      })
    } catch {
      setMapError('This browser could not start the interactive map. Enable WebGL or open RouteShield in a current browser.')
      return
    }
    mapRef.current=map
    map.touchZoomRotate.disableRotation()
    const resize = new ResizeObserver(()=>map.resize())
    resize.observe(canvas.current)
    map.on('style.load',()=>{
      addLayers(map)
      setReady(old=>old+1)
    })
    map.on('mousemove',event=>{
      if (!map.getLayer('route-hit')) return
      const hit = map.queryRenderedFeatures(event.point,{layers:['checkpoint-hit','route-hit']})[0]
      map.getCanvas().style.cursor=hit?'pointer':''
      const id=hit?.properties.route ?? null
      const container=map.getContainer()
      if (container.dataset.hoverRoute!==String(id)) {
        container.dataset.hoverRoute=String(id)
        current.current.onHover(id)
      }
    })
    map.on('mouseout',()=>{map.getContainer().dataset.hoverRoute='null';current.current.onHover(null)})
    map.on('click',event=>{
      if (!map.getLayer('route-hit')) return
      const hit=map.queryRenderedFeatures(event.point,{layers:['checkpoint-hit','route-hit']})[0]
      if (hit?.layer.id==='checkpoint-hit') setCheckpoint(Number(hit.properties.index))
      else if (hit) current.current.onSelect(String(hit.properties.route))
      else setCheckpoint(null)
    })
    map.on('error',event=>{
      if (!map.getLayer('routes') || ('sourceId' in event && event.sourceId === 'openmaptiles')) setBaseOffline(true)
    })
    const fullChange=()=>setFull(document.fullscreenElement===shell.current)
    document.addEventListener('fullscreenchange',fullChange)
    return ()=>{
      document.removeEventListener('fullscreenchange',fullChange)
      resize.disconnect()
      map.remove()
      mapRef.current=null
    }
  },[retry])

  useEffect(()=>{
    const map=mapRef.current
    const controller=new AbortController()
    const url=`https://tiles.openfreemap.org/styles/${light?'positron':'fiord'}`
    setBaseOffline(false)
    fetch(url,{signal:controller.signal}).then(response=>{
      if(!response.ok)throw new Error('Basemap unavailable')
      return response.json() as Promise<StyleSpecification>
    }).then(style=>{
      if(controller.signal.aborted || !map) return
      if(!light) style.layers=style.layers.map(entry=>{
        if(entry.id==='background' && entry.type==='background') return {...entry,paint:{'background-color':'#142335'}}
        if(entry.type==='symbol' && entry.id.includes('place') && entry.layout?.['text-field']) {
          const layout={...entry.layout}
          if(layout['icon-image']==='circle-11') delete layout['icon-image']
          return {...entry,layout,paint:{...entry.paint,'text-color':'#aec4d8','text-halo-color':'#142335','text-halo-width':1.25}}
        }
        return entry
      })
      map.setStyle(style,{diff:false})
    }).catch(()=>{
      if(controller.signal.aborted) return
      setBaseOffline(true)
      if(map) map.setStyle(baseStyle(light),{diff:false})
    })
    return ()=>controller.abort()
  },[light,retry])

  useEffect(()=>{
    const map=mapRef.current
    if(map?.getLayer('routes')) loadTrip(map,trip)
  },[trip,ready])

  useEffect(()=>{
    const map=mapRef.current
    if(map?.getLayer('routes')) loadSelection(map,trip,selected,hovered,showRisks,showPoints)
  },[trip,ready,selected,hovered,showRisks,showPoints])

  useEffect(()=>{
    const map=mapRef.current
    if(!map?.getLayer('weather-cells')) return
    const frame=requestAnimationFrame(()=>loadWeather(map,weather,layer,hour,showWeather))
    return ()=>cancelAnimationFrame(frame)
  },[weather,layer,hour,showWeather,ready])

  useEffect(()=>{
    const map=mapRef.current
    const bounds=trip && routeBounds(trip)
    if(map && bounds) map.fitBounds(bounds,{padding:{top:85,bottom:87,left:47,right:64},maxZoom:12,duration:reduced?0:750})
  },[trip,reduced])

  useEffect(()=>setCheckpoint(null),[selected,trip])
  const route=trip?.routes.find(route=>route.id===selected)
  const point=route?.checkpoints.find(item=>item.index===checkpoint)
  const fit=()=>{
    const map=mapRef.current
    const bounds=trip&&routeBounds(trip)
    if(map&&bounds) map.fitBounds(bounds,{padding:{top:83,right:64,bottom:84,left:47},maxZoom:12,duration:reduced?0:650})
    else map?.easeTo({center:[-106.65,39.35],zoom:6.15,duration:reduced?0:450})
  }
  const fullscreen=async ()=>{
    if(document.fullscreenElement) {await document.exitFullscreen();return}
    if(full) {setFull(false);return}
    try {
      if(!shell.current?.requestFullscreen) throw new Error()
      await shell.current.requestFullscreen()
    } catch {setFull(true)}
  }

  return <section className={`panel map-panel ${full?'map-full':''}`} ref={shell} aria-label="Interactive route map">
    <div className="map-canvas" ref={canvas}/>
    <div className="map-header">
      <div className="map-title"><MapPin size={14}/><strong>{trip ? `${trip.origin.name} → ${trip.destination.name}` : 'Trip corridor'}</strong></div>
      <div className="map-caption"><i className={`small-dot ${trip?.mode==='live'?'live-dot':''}`}/>{trip?.mode==='demo'?'DEMO CORRIDOR':trip?'LIVE CORRIDOR':'ROUTE MAP'}</div>
    </div>
    <div className="map-tools">
      <div className="map-tools-group">
        <button type="button" className="icon-button" title="Zoom in" aria-label="Zoom in" onClick={()=>mapRef.current?.zoomIn({duration:reduced?0:300})}><Plus size={17}/></button>
        <button type="button" className="icon-button" title="Zoom out" aria-label="Zoom out" onClick={()=>mapRef.current?.zoomOut({duration:reduced?0:300})}><Minus size={17}/></button>
      </div>
      <button type="button" className="icon-button tool" title="Fit map to route" aria-label="Fit map to route" onClick={fit}><Crosshair size={17}/></button>
      <button type="button" className="icon-button tool" title="Map layers" aria-label="Map layers" aria-expanded={showLayers}
        onClick={()=>setShowLayers(old=>!old)}><Layers3 size={17}/></button>
      <button type="button" className="icon-button tool" title={full?'Exit fullscreen':'Fullscreen map'} aria-label={full?'Exit fullscreen':'Fullscreen map'}
        onClick={()=>void fullscreen()}>{full?<Minimize size={16}/>:<Maximize size={16}/>}</button>
    </div>
    {showLayers && <div className="map-layer-menu"><strong>Map layers</strong>
      <label><input type="checkbox" checked={showWeather} onChange={event=>setShowWeather(event.target.checked)}/> Corridor weather</label>
      <label><input type="checkbox" checked={showRisks} onChange={event=>setShowRisks(event.target.checked)}/> ETA risk segments</label>
      <label><input type="checkbox" checked={showPoints} onChange={event=>setShowPoints(event.target.checked)}/> Checkpoint markers</label>
      <LayerSelect value={layer} change={setLayer} label="Map weather layer"/>
    </div>}
    {mapError && <div className="map-warning"><AlertCircle size={16}/><span>{mapError}</span><button type="button" onClick={()=>{setMapError('');setRetry(old=>old+1)}}>Retry</button></div>}
    {!mapError && baseOffline && <div className="basemap-notice"><AlertCircle size={13}/> Basemap unavailable</div>}
    {route && <div className="map-checkpoints"><Flag size={13}/><select aria-label="Inspect a checkpoint" value={checkpoint??''}
      onChange={event=>{
        const next=route.checkpoints.find(item=>item.index===Number(event.target.value))
        setCheckpoint(next?.index??null)
        if(next) mapRef.current?.easeTo({center:next.coordinate,duration:reduced?0:450})
      }}><option value="">Inspect checkpoint</option>
      {route.checkpoints.map(item=><option value={item.index} key={item.index}>{item.index} · {number(item.miles,1)} mi · {item.risk}</option>)}</select></div>}
    {point && trip && <CheckpointPanel point={point} zone={trip.timezone} close={()=>setCheckpoint(null)}/>}
    <RiskLegend/>
    {showWeather && weather?.samples.some(sample=>sample.hours[hour]?.[layers[layer].index]!=null) && <div className="heat-legend"><div className="legend-title">{layers[layer].label} <span>· {layers[layer].unit}</span></div>
      <i style={{background:`linear-gradient(90deg,${heatColors[layer].join(',')})`}}/>
      <div>{layers[layer].stops.map(stop=><span key={stop}>{stop}</span>)}</div>
    </div>}
  </section>
}
