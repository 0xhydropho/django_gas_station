from rest_framework import views
from rest_framework.response import Response
from django.conf import settings
from django.contrib.gis.geos import Point, LineString
from django.http import HttpResponse
import folium
import requests

from .services import Drive

def call_external_api(body):
    API_KEY = settings.ORS_API_KEY

    headers = {
        'Accept': 'application/json, application/geo+json, application/gpx+xml, img/png; charset=utf-8',
        'Authorization': API_KEY,
        'Content-Type': 'application/json; charset=utf-8'
    }

    try:
        response = requests.post('https://api.openrouteservice.org/v2/directions/driving-car/geojson', json=body, headers=headers)
    except RuntimeError as e:
        return Response(str(e), status=400)
    
    return response

class RouteAPIView(views.APIView):
    def get(self, request, *args, **kwargs):
        point_a_x, point_a_y = request.GET.get('from').split(',')
        point_b_x, point_b_y = request.GET.get('to').split(',')
        safety_margin = request.GET.get('safety_margin') or 0.9
        limit_search = request.GET.get('limit_search') or 5
        gas_station_buffer_miles = request.GET.get('gas_station_buffer_miles') or 10.0
        stop_penalty = request.GET.get('stop_penalty') or 100

        body = {
            "coordinates":[
                [float(point_a_x), float(point_a_y)],
                [float(point_b_x), float(point_b_y)],
            ]
        }

        response = call_external_api(body=body)
        
        geojson = response.json().get('features')[0].get('geometry')
        distance = response.json().get('features')[0].get('properties').get('summary').get('distance')
        route = LineString(geojson.get('coordinates')).wkt

        point_a = Point(float(point_a_x), float(point_a_y))
        point_b = Point(float(point_b_x), float(point_b_y))
        
        drive = Drive(point_a=point_a, point_b=point_b, route=route, distance=distance, safety_margin=safety_margin, gas_station_buffer_miles=gas_station_buffer_miles, limit_search=limit_search, stop_penalty=stop_penalty)
        
        try:
            path = drive.start()
        except RuntimeError as e:
            return Response(str(e), status=500)
        
        coordinates =[]
        for stop in path['stops']:
            coordinates.append(stop['geometry']['coordinates'])

        body = {
            "coordinates": coordinates
        }
        
        response = call_external_api(body=body)
        
        route_feature = response.json().get('features')[0]

        lon, lat = route_feature['geometry']['coordinates'][0]
        distance = route_feature.get('properties').get('summary').get('distance')
        distance_miles = round(distance / 1609.344, 2)
        total_cost = round(path['total_cost'], 2)

        map = folium.Map(location=[40, -97], zoom_start=5)

        for stop in path['stops']:
            name = stop['properties']['name']
            kind = stop['properties']['kind']
            lon, lat = stop['geometry']['coordinates']
            
            color = 'red'
            if kind == 'start':
                color = 'lightgreen'
            elif kind == 'end':
                color = 'lightblue'

            folium.Marker(location=[lat, lon], popup=name,icon=folium.Icon(color=color, icon="info-sign")).add_to(map)

        folium.GeoJson(
            route_feature,
            style_function=lambda x: {
                "color": "blue",
                "weight": 4,
                "opacity": 0.8
            }
        ).add_to(map)

        html_content = f"""
            <div style="position: absolute; display: flex; flex-direction: column; top: 10px; right: 10px; z-index: 1000; background-color: white; padding: 10px;">
                <span style="font-size: 32pt;">Total distance : {distance_miles} miles</span>
                <span style="font-size: 32pt;">Total cost : ${total_cost}</span>
            </div>
        """


        map.get_root().html.add_child(folium.Element(html_content))
        html = map.get_root().render()

        return HttpResponse(html, content_type="text/html")

    def post(self, request):
        point_a = request.data.get('point_a').split(',')
        point_b = request.data.get('point_b').split(',')
        safety_margin = request.data.get('safety_margin') or 0.9
        limit_search = request.data.get('limit_search') or 5
        gas_station_buffer_miles = request.data.get('gas_station_buffer_miles') or 10.0
        stop_penalty = request.data.get('stop_penalty') or 100

        body = {
            "coordinates":[
                point_a,
                point_b
            ]
        }

        response = call_external_api(body=body)
        
        geojson = response.json().get('features')[0].get('geometry')
        distance = response.json().get('features')[0].get('properties').get('summary').get('distance')
        route = LineString(geojson.get('coordinates')).wkt

        point_a = Point(point_a)
        point_b = Point(point_b)
        
        drive = Drive(point_a=point_a, point_b=point_b, route=route, distance=distance, safety_margin=safety_margin, gas_station_buffer_miles=gas_station_buffer_miles, limit_search=limit_search, stop_penalty=stop_penalty)
        try:
            path = drive.start()
        except RuntimeError as e:
            return Response(str(e), status=500)
        
        coordinates =[]
        for stop in path['stops']:
            coordinates.append(stop['geometry']['coordinates'])

        body = {
            "coordinates": coordinates
        }
        
        response = call_external_api(body=body)
        
        route_feature = response.json().get('features')[0]

        lon, lat = route_feature['geometry']['coordinates'][0]
        distance = route_feature.get('properties').get('summary').get('distance')
        distance_miles = round(distance / 1609.344, 2)
        total_cost = round(path['total_cost'], 2)

        map = folium.Map(location=[40, -97], zoom_start=5)

        for stop in path['stops']:
            name = stop['properties']['name']
            kind = stop['properties']['kind']
            lon, lat = stop['geometry']['coordinates']
            
            color = 'red'
            if kind == 'start':
                color = 'lightgreen'
            elif kind == 'end':
                color = 'lightblue'

            folium.Marker(location=[lat, lon], popup=name,icon=folium.Icon(color=color, icon="info-sign")).add_to(map)

        folium.GeoJson(
            route_feature,
            style_function=lambda x: {
                "color": "blue",
                "weight": 4,
                "opacity": 0.8
            }
        ).add_to(map)

        html_content = f"""
            <div style="position: absolute; display: flex; flex-direction: column; top: 10px; right: 10px; z-index: 1000; background-color: white; padding: 10px;">
                <span style="font-size: 32pt;">Total distance : {distance_miles} miles</span>
                <span style="font-size: 32pt;">Total cost : ${total_cost}</span>
            </div>
        """


        map.get_root().html.add_child(folium.Element(html_content))
        html = map.get_root().render()

        return HttpResponse(html, content_type="text/html")