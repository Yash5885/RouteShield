import {useEffect, useState} from 'react'
import {animate, motion, useReducedMotion} from 'motion/react'
import {AlertTriangle, ArrowDownRight, ArrowUpRight, Clock3, GitCompareArrows, ShieldAlert, ShieldCheck, Zap} from 'lucide-react'
import {duration, number, shortTime} from './format'
import {colors, riskLabels, type Analysis, type Route} from './types'

function Counter({value,digits=0}:{value:number;digits?:number}) {
  const reduce = useReducedMotion()
  const [current,setCurrent] = useState(value)
  useEffect(()=>{
    if (reduce) return
    const controller = animate(value * .96,value,{duration:.42,onUpdate:setCurrent})
    return ()=>controller.stop()
  },[value,reduce])
  return <>{number(reduce?value:current,digits)}</>
}

export function Distribution({route}:{route:Route}) {
  const label = riskLabels.map(level=>`${level} ${number(route.risk.mileage[level],1)} mi`).join(', ')
  return <div className="distribution" role="img" aria-label={label} title={label}>
    {riskLabels.map(level=>route.risk.mileage[level]>0 && <div key={level} style={{flexGrow:route.risk.mileage[level],background:colors[level]}}/>)}
  </div>
}

export function Comparison({analysis, selected, hovered, onSelect, onHover, busy}:{
  analysis:Analysis|null;selected:string|null;hovered:string|null;onSelect:(id:string)=>void;
  onHover:(id:string|null)=>void;busy:boolean
}) {
  const reduce = useReducedMotion()
  const recommendation = analysis?.recommendation
  const preferred = analysis?.routes.find(route=>route.id===recommendation?.route_id)
  const adjustment = recommendation?.versus_fastest
  const order = recommendation?.ranked_ids.map(id=>analysis?.routes.find(route=>route.id===id)) ?? []
  return <aside className="panel comparison">
    <div className="side-heading"><div className="heading-icon"><GitCompareArrows size={17}/></div>
      <div><h2>Route comparison</h2><p>{analysis ? `${analysis.routes.length} alternatives analyzed` : 'Weather-ranked alternatives'}</p></div></div>
    {recommendation && <div className={preferred?'recommendation':'recommendation blocked'}>
      <div className="recommend-icon">{preferred ? <ShieldCheck size={17}/> : <ShieldAlert size={17}/>}</div>
      <div><div className="recommend-title">{preferred ? `Route ${preferred.id} recommended` : 'No route recommended'}</div>
        <p>{recommendation.explanation}</p>
        {adjustment && adjustment.extra_seconds > 0 && <div className="tradeoff"><Clock3 size={12}/> +{duration(adjustment.extra_seconds)} vs. fastest</div>}
      </div>
    </div>}
    <div className="route-stack">
      {order.map((route,index)=>{
        if (!route || !analysis) return null
        const winner = route.id===recommendation?.route_id
        const fastest = route.id===recommendation?.fastest_id
        const barred = route.risk.mileage['No Travel'] > 0
        return <motion.button key={route.id+analysis.departure} type="button" aria-pressed={route.id===selected}
          className={`route-card ${route.id===selected?'selected':''} ${route.id===hovered?'hovered':''}`}
          initial={reduce?false:{opacity:0,y:8}} animate={{opacity:1,y:0}} transition={{duration:.2,delay:reduce?0:index*.055}}
          onFocus={()=>onHover(route.id)} onBlur={()=>onHover(null)} onPointerEnter={()=>onHover(route.id)} onPointerLeave={()=>onHover(null)}
          onClick={()=>onSelect(route.id)}>
          <div className="route-header"><span className={`route-number route-${route.id}`}>{String(route.id).padStart(2,'0')}</span>
            <div className="route-title"><span>Route {route.id}</span><small title={route.name}>{route.name}</small></div>
            {winner ? <span className="route-tag safe"><ShieldCheck size={12}/> Safest</span> :
              barred ? <span className="route-tag danger"><AlertTriangle size={12}/> No Travel</span> :
              fastest ? <span className="route-tag fastest"><Zap size={12}/> Fastest</span> :
              <span className="route-tag">{route.risk.complete?'Alternative':'Forecast gap'}</span>}
          </div>
          <div className="route-metrics"><span><Counter value={route.distance_miles}/> <small>mi</small></span>
            <span>{duration(route.duration_s)}</span><span className="arrival"><small>ETA</small> {shortTime(route.arrival,analysis.timezone)}</span></div>
          <Distribution route={route}/>
          <div className="route-mini">
            <span><i className="spark severe"/><b>{number(route.risk.mileage.Severe,1)}</b> mi severe</span>
            <span><i className="spark high"/><b>{number(route.risk.mileage.High,1)}</b> mi high</span>
            <span><b>{route.risk.average===null?'—':number(route.risk.average,3)}</b> avg</span>
          </div>
          <div className="route-foot"><span>{route.checkpoints.length} checkpoints</span><span>{number(route.risk.coverage*100)}% coverage</span>
            <span className={barred?'danger-text':undefined}>{number(route.risk.mileage['No Travel'],1)} mi No Travel</span>
            {fastest && (winner||barred) && <span><Zap size={11}/> Fastest</span>}
          </div>
        </motion.button>
      })}
      {!analysis && (busy ? <><div className="skeleton"/><div className="skeleton"/><div className="skeleton"/></> :
        <p className="empty-copy">Analyze a trip to compare route weather and travel time.</p>)}
    </div>
    {adjustment && preferred && preferred.id!==recommendation?.fastest_id && adjustment.severe_miles_delta!==0 &&
      <div className="comparison-foot" title="Compared with the fastest route">
      {adjustment.severe_miles_delta <= 0 ? <ArrowDownRight size={14}/> : <ArrowUpRight size={14}/>}
      <span>{number(Math.abs(adjustment.severe_miles_delta),1)} mi {adjustment.severe_miles_delta<0?'less':'more'} Severe risk vs. fastest</span>
    </div>}
  </aside>
}
