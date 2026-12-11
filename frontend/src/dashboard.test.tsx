import '@testing-library/jest-dom/vitest'
import {cleanup, fireEvent, render, screen, within} from '@testing-library/react'
import {afterEach, describe, expect, it, vi} from 'vitest'
import {Comparison} from './Comparison'
import {Forecast} from './Forecast'
import {RiskLegend} from './RouteMap'
import {departureUTC, defaults, tripSchema} from './format'
import type {Analysis, Route} from './types'

afterEach(cleanup)
window.matchMedia ??= () => ({matches:true,addEventListener:()=>{},removeEventListener:()=>{}} as unknown as MediaQueryList)

const base = defaults()
const fixtureRoute:Route = {
  id:'1',name:'Front Range',distance_miles:42,duration_s:2860,arrival:'2026-12-13T16:03:00Z',
  eta_method:'provider_segments',profile:'driving-hgv',geometry:[],segments:[],checkpoints:[],
  risk:{mileage:{Low:42,Moderate:0,High:0,Severe:0,'No Travel':0,Unknown:0},coverage:1,average:0,complete:true},
}
const fixture:Analysis = {
  routes:[fixtureRoute],mode:'demo',origin:{name:'Origin',latitude:40,longitude:-105},destination:{name:'Destination',latitude:41,longitude:-106},
  departure:'2026-12-13T15:00:00Z',timezone:'America/Denver',load_weight_lbs:42000,checkpoint_interval_miles:25,
  forecast_reference:'2026-12-13T15:00:00Z',forecast_retrieved_at:null,warnings:[],providers:{routing:'fixture',weather:'fixture'},
  recommendation:{route_id:'1',fastest_id:'1',ranked_ids:['1'],excluded:{},criteria:['Severe miles'],
    explanation:'The only fully covered route.',versus_fastest:{extra_seconds:0,high_miles_delta:0,severe_miles_delta:0}},
}

describe('departure form',()=>{
  it('rejects negative load, same locations, empty time and invalid checkpoints',()=>{
    for (const values of [{weight:-1},{destination:base.origin},{time:''},{interval:15}]) {
      expect(tripSchema.safeParse({...base,...values}).success).toBe(false)
    }
    expect(tripSchema.safeParse(base).success).toBe(true)
  })
  it('uses the departure timezone and catches DST gaps and ambiguity',()=>{
    expect(departureUTC('2026-12-13','08:00','America/Denver')).toBe('2026-12-13T15:00:00.000Z')
    expect(()=>departureUTC('2026-03-08','02:30','America/Denver')).toThrow(/does not exist/)
    expect(()=>departureUTC('2026-11-01','01:30','America/Denver')).toThrow(/twice/)
  })
})

describe('comparison',()=>{
  const inputs={selected:'1',hovered:null,onHover:vi.fn(),onSelect:vi.fn(),busy:false}
  it('shows eligible recommendation and selects a card',()=>{
    render(<Comparison {...inputs} analysis={fixture}/>)
    expect(screen.getByText('Route 1 recommended')).toBeInTheDocument()
    const card = screen.getByRole('button',{name:/Route 1/})
    expect(card).toHaveAttribute('aria-pressed','true')
    fireEvent.click(card)
    expect(inputs.onSelect).toHaveBeenCalledWith('1')
    expect(screen.getByRole('img',{name:/Low 42.0 mi/})).toBeInTheDocument()
  })
  it('reports coverage gaps without a safest badge',()=>{
    const route = {...fixtureRoute,risk:{...fixtureRoute.risk,coverage:.55,complete:false}}
    const analysis = {...fixture,routes:[route],recommendation:{...fixture.recommendation,route_id:null,fastest_id:'2',explanation:'Incomplete forecast coverage'}}
    render(<Comparison {...inputs} analysis={analysis}/>)
    expect(screen.getByText('Incomplete forecast coverage')).toBeInTheDocument()
    expect(screen.getByText('55% coverage')).toBeInTheDocument()
    expect(screen.queryByText('Safest')).not.toBeInTheDocument()
  })
})

it('shows forecast timestamp, lets users scrub, and reports missing weather',()=>{
  const setHour=vi.fn(), setLayer=vi.fn()
  render(<Forecast reference={fixture.forecast_reference} zone={fixture.timezone} hour={0} setHour={setHour}
    playing={false} setPlaying={vi.fn()} speed={1} setSpeed={vi.fn()} layer="risk" setLayer={setLayer} available hasValues={false}/>)
  const timeline=screen.getByRole('region',{name:'Forecast timeline'})
  expect(within(timeline).getByText(/no coverage/)).toBeInTheDocument()
  expect(within(timeline).getByRole('slider')).toHaveAttribute('aria-valuetext',expect.stringMatching(/Dec 13/))
  fireEvent.change(within(timeline).getByRole('slider'),{target:{value:'24'}})
  expect(setHour).toHaveBeenCalledWith(24)
  fireEvent.change(within(timeline).getByRole('combobox',{name:'Timeline weather layer'}),{target:{value:'wind'}})
  expect(setLayer).toHaveBeenCalledWith('wind')
})

it('labels risk categories independently of color',()=>{
  render(<RiskLegend/>)
  for (const level of ['Low','Moderate','High','Severe','No Travel','Unknown']) {
    expect(screen.getByText(level)).toBeInTheDocument()
  }
})
