import {useEffect, useId, useRef, useState, type ReactNode} from 'react'
import {useForm, useWatch} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {useQuery} from '@tanstack/react-query'
import {ArrowDownUp, ArrowRight, ChevronDown, CircleDot, Clock3, Crosshair, MapPin, Route as RouteIcon, SlidersHorizontal, Truck} from 'lucide-react'
import {searchPlaces, type TripInput} from './api'
import {dateTime, defaults, departureFields, departureUTC, tripSchema, zones, type FormValues} from './format'
import type {Analysis, Place} from './types'

function PlaceInput({label, kind, value, error, change, select, liveReady}:{
  label:string; kind:'origin'|'destination'; value:string; error?:string;
  change:(value:string)=>void; select:(value:Place)=>void; liveReady:boolean
}) {
  const id = useId()
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  useEffect(() => {
    const timer = window.setTimeout(()=>setQuery(value.trim()), 280)
    return () => window.clearTimeout(timer)
  },[value])
  const results = useQuery({
    queryKey:['places',query], queryFn:({signal})=>searchPlaces(query,signal),
    enabled:open && liveReady && value.trim() === query && query.length >= 2, staleTime:300_000, retry:false,
  })
  const options = query === value.trim() ? (results.data ?? []) : []
  const shown = open && liveReady && value.trim().length >= 2
  const choose = (place:Place) => {select(place); setOpen(false); setActive(-1)}
  const Icon = kind === 'origin' ? CircleDot : MapPin
  return <div className="field place-field">
    <label htmlFor={id}>{label}</label>
    <div className="input-shell">
      <Icon size={15} className={kind === 'origin' ? 'input-start' : 'input-end'}/>
      <input id={id} value={value} placeholder="City or address"
        role="combobox" aria-autocomplete="list" aria-expanded={shown} aria-controls={shown ? id+'-options' : undefined}
        aria-activedescendant={shown && active >= 0 && options[active] ? id+'-option-'+active : undefined}
        aria-invalid={!!error} aria-describedby={error ? id+'-error' : undefined} autoComplete="off"
        onChange={event=>{change(event.target.value); setOpen(true); setActive(-1)}}
        onBlur={()=>setOpen(false)} onKeyDown={event=>{
          if (event.key === 'Escape') setOpen(false)
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault(); setOpen(true)
            const delta = event.key === 'ArrowDown' ? 1 : -1
            setActive(index=>options.length ? (index < 0 && delta < 0 ? options.length-1 : (index+delta+options.length)%options.length) : -1)
          }
          if (event.key === 'Enter' && shown && options[active]) {
            event.preventDefault(); choose(options[active])
          }
        }} />
    </div>
    {shown && <div className="place-menu" id={id+'-options'} role="listbox" aria-label={label+' suggestions'}>
      {options.map((place,index)=><div key={JSON.stringify([place.name,place.longitude,place.latitude])} id={id+'-option-'+index} role="option"
        aria-selected={index===active} onMouseDown={event=>event.preventDefault()} onClick={()=>choose(place)}>
          <MapPin size={13}/> {place.name}
      </div>)}
      {!options.length && <div className="place-message">{results.isError ? results.error.message :
        results.isFetching || query !== value.trim() ? 'Searching locations…' :
          results.isSuccess ? 'No matches. Try a nearby city or a full address.' : 'Type a city or address.'}</div>}
    </div>}
    {error && <small className="field-error" id={id+'-error'}>{error}</small>}
  </div>
}

function Section({icon, title, children}:{icon:ReactNode; title:string; children:ReactNode}) {
  return <section className="form-section"><h3>{icon}{title}</h3>{children}</section>
}

function tripFields(analysis:Analysis):FormValues {
  return {origin:analysis.origin.name,destination:analysis.destination.name,
    ...departureFields(analysis.departure,analysis.timezone),timezone:analysis.timezone,
    weight:analysis.load_weight_lbs,interval:analysis.checkpoint_interval_miles}
}

export function Planner({analysis, busy, liveReady, submit, demo}:{analysis:Analysis|null;busy:boolean;liveReady:boolean;
  submit:(data:TripInput)=>void;demo:()=>void}) {
  const [selected, setSelected] = useState<Partial<Record<'origin'|'destination',Place>>>(()=>
    analysis ? {origin:analysis.origin,destination:analysis.destination} : {})
  const lastResult = useRef<Analysis|null>(null)
  const {register, control, handleSubmit, formState:{errors,isDirty}, setValue, setError, reset, getValues} = useForm<FormValues>({
    resolver:zodResolver(tripSchema), defaultValues:analysis ? tripFields(analysis) : defaults(),
  })
  const [origin,destination,interval] = useWatch({control,name:['origin','destination','interval']})
  useEffect(() => {
    if (!analysis || analysis===lastResult.current) return
    const firstResult = !lastResult.current
    lastResult.current = analysis
    if (analysis.mode!=='demo' || (firstResult && isDirty)) return
    reset(tripFields(analysis))
    setSelected({origin:analysis.origin,destination:analysis.destination})
  },[analysis,isDirty,reset])

  const send = handleSubmit(fields=>{
    try {
      const departure = departureUTC(fields.date,fields.time,fields.timezone)
      const endpoint = (key:'origin'|'destination') => selected[key]?.name === fields[key] ? selected[key] : fields[key]
      submit({mode:'live',origin:endpoint('origin'),destination:endpoint('destination'),
        departure_time:departure,timezone:fields.timezone,load_weight_lbs:fields.weight,checkpoint_interval_miles:fields.interval})
    } catch (error) {
      setError('time',{message:(error as Error).message})
    }
  })

  return <aside className="panel planner">
    <div className="side-heading"><div className="heading-icon"><SlidersHorizontal size={17}/></div>
      <div><h2>Trip setup</h2><p>Configure your departure</p></div></div>
    <form onSubmit={send} noValidate>
      <Section icon={<RouteIcon size={14}/>} title="Itinerary">
        <div className="itinerary">
          {(['origin','destination'] as const).map(key=><PlaceInput key={key} label={key==='origin'?'Origin':'Destination'} kind={key}
            value={key==='origin'?origin:destination} error={errors[key]?.message} liveReady={liveReady}
            change={value=>{setValue(key,value,{shouldDirty:true,shouldValidate:!!errors[key]}); setSelected(old=>({...old,[key]:undefined}))}}
            select={value=>{setValue(key,value.name,{shouldDirty:true,shouldValidate:true}); setSelected(old=>({...old,[key]:value}))}}/>)}
          <button type="button" className="icon-button swap" aria-label="Swap origin and destination" title="Swap origin and destination"
            onClick={()=>{setValue('origin',destination,{shouldDirty:true});setValue('destination',origin,{shouldDirty:true});setSelected(old=>({origin:old.destination,destination:old.origin}))}}><ArrowDownUp size={15}/></button>
        </div>
      </Section>
      <Section icon={<Clock3 size={14}/>} title="Departure">
        <div className="departure-fields">
          <label className="field">Date<input type="date" {...register('date')} aria-invalid={!!errors.date}/>
            {errors.date && <small className="field-error" role="alert">{errors.date.message}</small>}</label>
          <label className="field">Time<input type="time" {...register('time')} aria-invalid={!!errors.time}/>
            {errors.time && <small className="field-error" role="alert">{errors.time.message}</small>}</label>
        </div>
        <label className="field time-zone"><span>Departure timezone</span><div className="select-wrap">
          <select {...register('timezone')}>{zones.map(([identifier,label])=><option key={identifier} value={identifier}>{label}</option>)}</select><ChevronDown size={13}/>
        </div></label>
      </Section>
      <Section icon={<Truck size={15}/>} title="Vehicle & sampling">
        <label className="field">Load weight<div className="input-shell weight"><input type="number" min="0" max="200000" step="1"
          {...register('weight',{valueAsNumber:true})} aria-invalid={!!errors.weight}/><span>lb</span></div>
          {errors.weight && <small className="field-error" role="alert">{errors.weight.message}</small>}</label>
        <fieldset className="interval"><legend>Checkpoint interval</legend>
          <div className="segmented">{([10,25,50] as const).map(value=><label key={value} className={interval===value?'current':''}>
            <input type="radio" name="checkpoint-interval" checked={interval===value} value={value} onChange={()=>setValue('interval',value,{shouldDirty:true})}/>
            {value} mi</label>)}</div>
        </fieldset>
      </Section>
      <div className="form-actions">
        <button type="submit" className="primary-button" disabled={busy}><Crosshair size={17}/> <span>Analyze Routes</span><ArrowRight size={16}/></button>
        {analysis?.mode === 'demo' && <button type="button" className="text-button" disabled={busy} onClick={()=>{
          const {date,time,timezone,weight,interval} = getValues()
          try {
            submit({mode:'demo',timezone,departure_time:departureUTC(date,time,timezone),load_weight_lbs:weight,checkpoint_interval_miles:interval})
          } catch (error) { setError('time',{message:(error as Error).message}) }
        }}>Recalculate demo with these settings</button>}
        {!analysis && <button type="button" className="text-button" disabled={busy} onClick={demo}>Try the Colorado demo</button>}
      </div>
    </form>
    {analysis && <div className="run-context"><span className="small-dot"/><div><strong>{analysis.mode==='demo'?'Demo trip departure':'Analyzed departure'}</strong>
      <div>{dateTime(analysis.departure,analysis.timezone)}</div></div></div>}
  </aside>
}
