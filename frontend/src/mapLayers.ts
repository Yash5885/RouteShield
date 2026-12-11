import {LngLatBounds, type GeoJSONSource, type Map, type StyleSpecification} from 'maplibre-gl'
import type {FeatureCollection, LineString, Point} from 'geojson'
import {colors, layers, type Analysis, type Layer, type Timeline} from './types'

const empty:FeatureCollection = {type:'FeatureCollection',features:[]}
export const routeColors:Record<string,string> = {'1':'#67abff','2':'#b59af8','3':'#4edbb6'}
export const heatColors = {
  risk:['#3298c1','#ecd35c','#fa8b46','#fb6669','#e753a0'],
  wind:['#365ac8','#238ac7','#55d2cf','#ecc854','#ff804e'],
  rain:['#293c78','#376bbb','#3ca6c8','#67d9bb','#ead56a'],
  snow:['#394b90','#666fda','#9b91ef','#b6baef','#e6ddff'],
  temperature:['#4282db','#65c2cf','#86d7ab','#f0c76e','#f46a54'],
} satisfies Record<Layer,string[]>

export const baseStyle = (light:boolean):StyleSpecification => ({
  version:8, sources:{}, layers:[{id:'background',type:'background',paint:{'background-color':light?'#e2e7e8':'#132336'}}],
})

export function addLayers(map:Map) {
  for (const id of ['corridor','paths','risks','checkpoints','ends']) map.addSource(id,{type:'geojson',data:empty})
  map.addLayer({id:'weather-cells',type:'circle',source:'corridor',paint:{
    'circle-color':['get','color'],
    'circle-radius':['interpolate',['exponential',1.6],['zoom'],4,11,6,48,8,103,11,200],
    'circle-blur':.79,
    'circle-opacity':['interpolate',['linear'],['get','strength'],0,.08,1,.47],
  }})
  map.addLayer({id:'route-outlines',type:'line',source:'paths',layout:{'line-cap':'round','line-join':'round'},paint:{
    'line-color':'#092236','line-opacity':.8,'line-width':9,
  }})
  map.addLayer({id:'routes',type:'line',source:'paths',layout:{'line-cap':'round','line-join':'round'},paint:{
    'line-color':['get','color'],
    'line-width':['case',['boolean',['feature-state','selected'],false],5,['boolean',['feature-state','hovered'],false],6,3.4],
    'line-opacity':['case',['boolean',['feature-state','selected'],false],1,['boolean',['feature-state','hovered'],false],1,.78],
  }})
  map.addLayer({id:'route-risk',type:'line',source:'risks',filter:['==',['get','route'],''],layout:{'line-cap':'round','line-join':'round'},paint:{
    'line-color':['get','color'],'line-width':4.4,'line-opacity':.96,
  }})
  map.addLayer({id:'route-unknown',type:'line',source:'risks',filter:['==',['get','route'],''],paint:{
    'line-color':'#8f9eac','line-dasharray':[2,1.7],'line-width':3.3,
  }})
  map.addLayer({id:'route-hit',type:'line',source:'paths',paint:{'line-width':17,'line-opacity':0}})
  map.addLayer({id:'checkpoint-dots',type:'circle',source:'checkpoints',filter:['==',['get','route'],''],paint:{
    'circle-color':['get','color'],'circle-radius':['interpolate',['linear'],['zoom'],4,3,7,4.2,11,6.5],
    'circle-stroke-color':'#0b1927','circle-stroke-width':1.55,'circle-opacity':.98,
  }})
  map.addLayer({id:'checkpoint-hit',type:'circle',source:'checkpoints',filter:['==',['get','route'],''],paint:{
    'circle-radius':13,'circle-opacity':0,
  }})
  map.addLayer({id:'endpoint-glow',type:'circle',source:'ends',paint:{
    'circle-color':['get','color'],'circle-radius':14,'circle-opacity':.18,
  }})
  map.addLayer({id:'endpoint',type:'circle',source:'ends',paint:{
    'circle-color':'#102030','circle-radius':7,'circle-stroke-color':['get','color'],'circle-stroke-width':3,
  }})
}

export function loadTrip(map:Map, trip:Analysis|null) {
  const paths:FeatureCollection<LineString> = {type:'FeatureCollection',features:[]}
  const risks:FeatureCollection<LineString> = {type:'FeatureCollection',features:[]}
  const checkpoints:FeatureCollection<Point> = {type:'FeatureCollection',features:[]}
  const ends:FeatureCollection<Point> = {type:'FeatureCollection',features:[]}
  for (const route of trip?.routes ?? []) {
    paths.features.push({id:Number(route.id),type:'Feature',geometry:{type:'LineString',coordinates:route.geometry},
      properties:{route:route.id,color:routeColors[route.id] ?? routeColors['1']}})
    for (const segment of route.segments) {
      risks.features.push({type:'Feature',geometry:{type:'LineString',coordinates:segment.coordinates},
        properties:{route:route.id,color:colors[segment.risk],risk:segment.risk}})
    }
    for (const cp of route.checkpoints) {
      checkpoints.features.push({type:'Feature',geometry:{type:'Point',coordinates:cp.coordinate},properties:{
        route:route.id,index:cp.index,color:colors[cp.known_no_travel?'No Travel':cp.risk],
      }})
    }
  }
  if (trip) {
    const route = trip.routes.find(route=>route.id===trip.recommendation.route_id) ?? trip.routes[0]
    const points = [route.geometry[0], route.geometry.at(-1)!]
    points.forEach((point,i)=>ends.features.push({type:'Feature',geometry:{type:'Point',coordinates:point},
      properties:{color:i?'#fbcd7d':'#70bdff'}}))
  }
  map.getSource<GeoJSONSource>('paths')?.setData(paths)
  map.getSource<GeoJSONSource>('risks')?.setData(risks)
  map.getSource<GeoJSONSource>('checkpoints')?.setData(checkpoints)
  map.getSource<GeoJSONSource>('ends')?.setData(ends)
}

export function loadSelection(map:Map, trip:Analysis|null, selected:string|null, hovered:string|null, risks:boolean, points:boolean) {
  for (const route of trip?.routes ?? []) {
    map.setFeatureState({source:'paths',id:Number(route.id)},{selected:route.id===selected,hovered:route.id===hovered})
  }
  map.setFilter('route-risk',['all',['==',['get','route'],risks?(selected??''):''],['!=',['get','risk'],'Unknown']])
  map.setFilter('route-unknown',['all',['==',['get','route'],risks?(selected??''):''],['==',['get','risk'],'Unknown']])
  for (const id of ['checkpoint-dots','checkpoint-hit']) map.setFilter(id,['==',['get','route'],points?(selected??''):''])
}

function cellColor(layer:Layer, intensity:number) {
  const palette = heatColors[layer]
  if (layer==='risk') return palette[Math.round(intensity*4)]
  const value = intensity * (palette.length - 1)
  const low = Math.floor(value)
  const high = Math.min(palette.length - 1,low + 1)
  const fraction = value-low
  const channel = (offset:number) => Math.round(parseInt(palette[low].slice(offset,offset+2),16) * (1-fraction)
    + parseInt(palette[high].slice(offset,offset+2),16)*fraction)
  return `rgb(${channel(1)},${channel(3)},${channel(5)})`
}

export function loadWeather(map:Map, weather:Timeline|null, layer:Layer, hour:number, visible:boolean) {
  const config = layers[layer]
  const data:FeatureCollection<Point> = {type:'FeatureCollection',features:[]}
  if (visible) for (const sample of weather?.samples??[]) {
    const value = sample.hours[hour]?.[config.index]
    if (value===null || value===undefined) continue
    const strength = Math.min(1,Math.max(0,value/config.max))
    data.features.push({type:'Feature',geometry:{type:'Point',coordinates:sample.coordinate},
      properties:{strength,color:cellColor(layer,strength)}})
  }
  map.getSource<GeoJSONSource>('corridor')?.setData(data)
}

export function routeBounds(trip:Analysis) {
  const first = trip.routes[0]?.geometry[0]
  if (!first) return undefined
  const bounds = new LngLatBounds()
  for (const route of trip.routes) for (const [lon,lat] of route.geometry) {
    const wrapped = first[0]+((lon-first[0]+540)%360)-180
    bounds.extend([wrapped,lat])
  }
  return bounds
}
