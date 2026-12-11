import {Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts'
import {Activity, AlertTriangle, Route as RouteIcon, ShieldCheck} from 'lucide-react'
import {dateTime, number} from './format'
import {colors, riskLabels, type Analysis, type Route} from './types'

export function Insights({trip,route,choose,back}:{trip:Analysis|null;route:Route|undefined;choose:(id:string)=>void;back:()=>void}) {
  if (!trip || !route) return <section className="panel insights-empty"><Activity size={28}/><h2>Risk insights</h2>
    <p>Analyze a trip to see risk mileage and checkpoint readings.</p>
    <button className="primary-button" onClick={back}>Go to Route Planner</button></section>
  return <div className="insights">
    <section className="panel insight-chart">
      <div className="side-heading"><div className="heading-icon"><Activity size={17}/></div><div><h2>Risk mileage by route</h2>
        <p>Each interval reflects the higher applicable risk at its endpoints.</p></div></div>
      <div className="chart"><ResponsiveContainer width="100%" height="100%">
        <BarChart layout="vertical" data={trip.routes.map(item=>({route:`Route ${item.id}`,...item.risk.mileage}))}
          margin={{top:16,right:23,left:9,bottom:10}}>
          <CartesianGrid stroke="var(--border)" horizontal={false}/><XAxis type="number" unit=" mi" stroke="var(--muted)" fontSize={12}/>
          <YAxis type="category" dataKey="route" stroke="var(--muted)" width={65} fontSize={12}/>
          <Tooltip formatter={(value)=>`${number(Number(value),1)} mi`}
            contentStyle={{background:'var(--panel)',border:'1px solid var(--border)',borderRadius:8,color:'var(--text)'}}/>
          {riskLabels.map(level=><Bar stackId="distance" key={level} dataKey={level} fill={colors[level]} maxBarSize={24} isAnimationActive={false}/>)}
        </BarChart>
      </ResponsiveContainer></div>
      <div className="legend-items insight-legend">{riskLabels.map(level=><span key={level}><i style={{background:colors[level]}}/>{level}</span>)}</div>
    </section>
    <section className="panel insight-ranking"><div className="side-heading"><div className="heading-icon"><ShieldCheck size={17}/></div>
      <div><h2>Recommendation logic</h2><p>{trip.recommendation.explanation}</p></div></div>
      <ol>{trip.recommendation.criteria.map((criterion,index)=><li key={criterion}><span>{index+1}</span>{criterion}</li>)}</ol>
      {Object.entries(trip.recommendation.excluded).map(([id,reason])=><p className="insight-exclusion" key={id}>
        <AlertTriangle size={15}/> Route {id} · {reason}</p>)}
    </section>
    <section className="panel insight-table">
      <div className="side-heading"><div className="heading-icon"><RouteIcon size={17}/></div>
        <div><h2>Checkpoint manifest</h2><p>{route.eta_method==='provider_segments'?'Arrival estimates use provider segment durations.':'Arrival estimates use proportional route distance.'}</p></div>
        <select aria-label="Route for checkpoint manifest" value={route.id} onChange={event=>choose(event.target.value)}>
          {trip.routes.map(item=><option key={item.id} value={item.id}>Route {item.id} · {item.name}</option>)}</select>
      </div>
      <div className="table-scroll"><table><thead><tr>
        <th scope="col">Stop</th><th scope="col">Distance</th><th scope="col">Arrival estimate</th><th scope="col">Wind</th>
        <th scope="col">Rain</th><th scope="col">Snow</th><th scope="col">Risk at ETA</th>
      </tr></thead><tbody>{route.checkpoints.map(point=><tr key={point.index}>
        <td>{String(point.index).padStart(2,'0')}</td><td>{number(point.miles,1)} mi</td><td>{dateTime(point.eta,trip.timezone)}</td>
        {([[point.weather.wind_mph,'mph'],[point.weather.rain_in,'in/hr'],[point.weather.snow_in,'in/hr']] as const)
          .map(([value,unit],i)=><td key={i}>{value===null?'Unavailable':`${number(value,i===0?1:2)} ${unit}`}</td>)}
        <td><span className="table-risk"><i style={{background:colors[point.risk]}}/>{point.risk}</span>{point.escalation && <small title={point.escalation}> · Load rule</small>}</td>
      </tr>)}</tbody></table></div>
    </section>
  </div>
}
