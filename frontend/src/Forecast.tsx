import {useEffect} from 'react'
import {ChevronDown, CloudSun, Pause, Play, RotateCcw, SkipBack, SkipForward} from 'lucide-react'
import {dateTime} from './format'
import {layers, type Layer} from './types'

export function LayerSelect({value,change,label='Weather layer'}:{value:Layer;change:(value:Layer)=>void;label?:string}) {
  return <div className="select-wrap layer-select"><select value={value} aria-label={label} onChange={event=>change(event.target.value as Layer)}>
    {Object.entries(layers).map(([key,layer])=><option key={key} value={key}>{layer.label}</option>)}</select><ChevronDown size={13}/></div>
}

export function Forecast({reference,zone,hour,setHour,playing,setPlaying,speed,setSpeed,layer,setLayer,available,hasValues}:{
  reference:string|null;zone:string;hour:number;setHour:(value:number|((previous:number)=>number))=>void;
  playing:boolean;setPlaying:(value:boolean)=>void;speed:number;setSpeed:(value:number)=>void;
  layer:Layer;setLayer:(value:Layer)=>void;available:boolean;hasValues:boolean
}) {
  useEffect(()=>{
    if (!playing || !available) return
    const timer = window.setInterval(()=>setHour(old=>old>=48?0:old+1),900/speed)
    return ()=>window.clearInterval(timer)
  },[playing,speed,setHour,available])
  const target = reference ? new Date(Date.parse(reference)+hour*3_600_000) : null
  return <section className="panel forecast" aria-label="Forecast timeline">
    <div className="forecast-heading">
      <div className="heading-icon"><CloudSun size={17}/></div>
      <div><h2>Forecast timeline</h2><p>{reference ? `Hour 0 · ${dateTime(reference,zone)}` : 'Available after route analysis'}</p></div>
      <div className="forecast-date">{target ? <><span className="hour-tag">+{String(hour).padStart(2,'0')}h</span><time dateTime={target.toISOString()}>{dateTime(target,zone)}</time></>:null}</div>
      <LayerSelect value={layer} change={setLayer} label="Timeline weather layer"/>
    </div>
    <div className="timeline">
      <div className="play-controls">
        <button type="button" className="icon-button play" title={playing?'Pause forecast':'Play forecast'} aria-label={playing?'Pause forecast':'Play forecast'}
          disabled={!available} onClick={()=>setPlaying(!playing)}>{playing?<Pause size={15}/>:<Play size={15} fill="currentColor"/>}</button>
        <button type="button" className="icon-button step" aria-label="Previous forecast hour" title="Previous forecast hour" disabled={!available||hour===0}
          onClick={()=>{setPlaying(false);setHour(hour-1)}}><SkipBack size={14}/></button>
        <button type="button" className="icon-button step" aria-label="Next forecast hour" title="Next forecast hour" disabled={!available||hour===48}
          onClick={()=>{setPlaying(false);setHour(hour+1)}}><SkipForward size={14}/></button>
      </div>
      <div className="timeline-track">
        <input type="range" min="0" max="48" step="1" value={hour} aria-label="Forecast hour" disabled={!available}
          aria-valuetext={target ? dateTime(target,zone) : undefined}
          style={{'--position':`${hour/48*100}%`} as React.CSSProperties}
          onChange={event=>{setPlaying(false);setHour(Number(event.target.value))}}/>
        <div className="timeline-ticks" aria-hidden="true">{[0,6,12,18,24,30,36,42,48].map(tick=><span key={tick}>+{tick}h</span>)}</div>
      </div>
      <select className="speed" aria-label="Playback speed" title="Playback speed" value={speed} onChange={event=>setSpeed(Number(event.target.value))}>
        {[.5,1,2,4].map(value=><option key={value} value={value}>{value}×</option>)}
      </select>
      <button type="button" className="icon-button reset" aria-label="Reset forecast to hour zero" title="Reset forecast to hour zero" disabled={!available}
        onClick={()=>{setPlaying(false);setHour(0)}}><RotateCcw size={14}/></button>
    </div>
    {available && !hasValues && <p className="forecast-gap">This layer has no coverage for the selected hour.</p>}
  </section>
}
