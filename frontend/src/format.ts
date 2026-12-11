import {z} from 'zod'

export const tripSchema = z.object({
  origin:z.string().trim().min(2,'Enter a starting location.').max(200),
  destination:z.string().trim().min(2,'Enter a destination.').max(200),
  date:z.string().regex(/^\d{4}-\d{2}-\d{2}$/,'Choose a departure date.'),
  time:z.string().regex(/^\d{2}:\d{2}$/,'Choose a departure time.'),
  timezone:z.string().min(1,'Choose a timezone.'),
  weight:z.number({error:'Enter a load weight.'}).int('Use a whole number.').min(0,'Weight must be zero or greater.').max(200000,'Maximum load is 200,000 lb.'),
  interval:z.union([z.literal(10),z.literal(25),z.literal(50)]),
}).superRefine((data, ctx) => {
  if (data.origin.toLowerCase() === data.destination.toLowerCase()) {
    ctx.addIssue({code:'custom',path:['destination'],message:'Choose a different destination.'})
  }
})

export type FormValues = z.infer<typeof tripSchema>

export const zones: [string,string][] = [
  ['America/New_York','Eastern Time'], ['America/Chicago','Central Time'],
  ['America/Denver','Mountain Time'], ['America/Los_Angeles','Pacific Time'],
  ['America/Phoenix','Arizona Time'], ['America/Anchorage','Alaska Time'],
  ['Pacific/Honolulu','Hawaii Time'], ['UTC','UTC'],
]

function localParts(date:Date, zone:string) {
  return Object.fromEntries(new Intl.DateTimeFormat('en-US', {
    timeZone:zone, year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hourCycle:'h23',
  }).formatToParts(date).map(({type,value})=>[type,value]))
}

export function departureUTC(date:string, time:string, zone:string) {
  const wall = Date.parse(date + 'T' + time + ':00Z')
  if (!Number.isFinite(wall)) throw new Error('Choose a valid departure date and time.')
  const offsets = new Set([-86400000, 0, 86400000].map(delta => {
    const probe = new Date(wall + delta)
    const {year,month,day,hour,minute} = localParts(probe,zone)
    return Date.parse(`${year}-${month}-${day}T${hour}:${minute}:00Z`) - probe.getTime()
  }))
  const matches = [...offsets].map(offset=>new Date(wall-offset)).filter(candidate => {
    const {year,month,day,hour,minute} = localParts(candidate,zone)
    return `${year}-${month}-${day}` === date && `${hour}:${minute}` === time
  }).sort((a,b)=>a.getTime()-b.getTime())
  if (matches.length !== 1) throw new Error(matches.length ? 'That time occurs twice when clocks change. Choose a different departure time.' : 'That time does not exist in the selected timezone. Choose a different departure time.')
  return matches[0].toISOString()
}

export function defaults(): FormValues {
  const timezone = 'America/Denver'
  const nextHour = new Date(Math.ceil((Date.now()+60_000)/3_600_000)*3_600_000)
  return {origin:'Denver, CO', destination:'Grand Junction, CO', ...departureFields(nextHour,timezone), timezone, weight:42000, interval:25}
}

export function departureFields(at:string|Date, zone:string) {
  const {year,month,day,hour,minute} = localParts(new Date(at),zone)
  return {date:`${year}-${month}-${day}`,time:`${hour}:${minute}`}
}

export const number = (value:number, digits=0) => value.toLocaleString('en-US',{maximumFractionDigits:digits,minimumFractionDigits:digits})
export const shortTime = (value:string|Date, timeZone:string) => new Intl.DateTimeFormat('en-US',{hour:'numeric',minute:'2-digit',timeZone}).format(new Date(value))
export const dateTime = (value:string|Date, timeZone:string) => new Intl.DateTimeFormat('en-US',{
  month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone,timeZoneName:'short',
}).format(new Date(value))
export const duration = (seconds:number) => {
  const minutes = Math.round(seconds/60)
  return minutes < 60 ? `${minutes}m` : `${Math.floor(minutes/60)}h ${String(minutes%60).padStart(2,'0')}m`
}
