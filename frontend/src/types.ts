export const riskLabels = ['Low', 'Moderate', 'High', 'Severe', 'No Travel', 'Unknown'] as const
export type Risk = typeof riskLabels[number]
export const colors: Record<Risk, string> = {Low:'#34d3a6', Moderate:'#f6cc60', High:'#fb994f', Severe:'#fb6a69', 'No Travel':'#ed63a1', Unknown:'#8699b1'}
export type Coord = [number, number]
export type Place = {name: string; latitude: number; longitude: number}
export type Mode = 'demo' | 'live'
export type Weather = {temperature_f:number|null; wind_mph:number|null; rain_in:number|null; snow_in:number|null}
export type Checkpoint = {
  index:number; coordinate:Coord; miles:number; eta:string; weather:Weather; forecast_at:string|null;
  retrieved_at:string|null; forecast_provider?:string|null; risk:Risk; risk_score:number|null; individual:Record<'wind'|'rain'|'snow',Risk>;
  escalation:string|null; known_no_travel:boolean; reasons:string[]
}
export type Route = {
  id:string; name:string; distance_miles:number; duration_s:number; arrival:string;
  eta_method:'provider_segments'|'distance_proportional'; profile:string; geometry:Coord[];
  risk:{mileage:Record<Risk,number>; average:number|null; coverage:number; complete:boolean};
  checkpoints:Checkpoint[]; segments:{risk:Risk;coordinates:Coord[]}[]
}
export type Analysis = {
  mode:Mode; origin:Place; destination:Place; departure:string; timezone:string; load_weight_lbs:number;
  checkpoint_interval_miles:10|25|50; routes:Route[];
  recommendation:{
    route_id:string|null; fastest_id:string; ranked_ids:string[]; excluded:Record<string,string>;
    criteria:string[]; explanation:string;
    versus_fastest:{extra_seconds:number; high_miles_delta:number; severe_miles_delta:number}|null
  };
  warnings:string[]; forecast_reference:string; forecast_retrieved_at:string|null; providers:{routing:string;weather:string}
}
export type WeatherFrame = [number|null,number|null,number|null,number|null,number|null]
export type Timeline = {reference:string; samples:{coordinate:Coord; hours:WeatherFrame[]; provider?:string|null}[]}
export type Layer = 'risk'|'wind'|'rain'|'snow'|'temperature'
export const layers: Record<Layer,{label:string; unit:string; index:number; max:number; stops:string[]}> = {
  risk: {label:'Combined risk', unit:'Risk severity', index:4, max:4, stops:['Low','High','No Travel']},
  wind: {label:'Wind speed', unit:'mph', index:1, max:60, stops:['0','30','60+']},
  rain: {label:'Rain intensity', unit:'in/hr', index:2, max:1, stops:['0','0.5','1+']},
  snow: {label:'Snow intensity', unit:'in/hr', index:3, max:3, stops:['0','1.5','3+']},
  temperature: {label:'Temperature', unit:'°F', index:0, max:100, stops:['0','50','100+']},
}
