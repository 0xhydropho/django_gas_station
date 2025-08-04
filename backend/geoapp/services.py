from django.db import connection
from django.contrib.gis.geos import GEOSGeometry
from django.contrib.gis.geos import Point, LineString

# Default value
MILES_TO_METERS = 1609.344
FULL_TANK_RANGE_MILES = 500.0
MILES_PER_GALLON = 10.0
SAFETY_MARGIN = 0.90
GAS_STATION_BUFFER_MILES = 10.0
LIMIT_CHEAPEST_AND_CLOSEST_GAS_STATION_SEARCH = 5
STOP_PENALTY = 100

# Convert miles to meters
def miles_to_meters(miles):
    return miles * MILES_TO_METERS

# Convert meters to miles
def meters_to_miles(meters):
    return meters / MILES_TO_METERS

class Drive:
    def __init__(self, point_a:Point, point_b:Point, route:LineString, distance:float, safety_margin=SAFETY_MARGIN, gas_station_buffer_miles=GAS_STATION_BUFFER_MILES, limit_search=LIMIT_CHEAPEST_AND_CLOSEST_GAS_STATION_SEARCH, stop_penalty=STOP_PENALTY):
        self.point_a = point_a
        self.point_b = point_b
        self.route = route
        self.distance = meters_to_miles(distance)
        self.safety_range = FULL_TANK_RANGE_MILES * safety_margin
        self.gas_station_buffer_miles = gas_station_buffer_miles
        self.limit_search = limit_search
        self.stop_penalty = stop_penalty
        self.full_tank_gallons = FULL_TANK_RANGE_MILES / MILES_PER_GALLON


    def _execute_sql(self, sql, params):
        with connection.cursor() as cursor:
            cursor.execute(sql=sql, params=params)
            return cursor.fetchall()

    def _leg_distance_miles(self, fraction_start, fraction_end):
        # Check if object has cache
        if not hasattr(self, "_leg_cache"):
            self._leg_cache = {}
        key = (fraction_start, fraction_end)
        if key in self._leg_cache:
            return self._leg_cache[key]
        
        sql = """
            SELECT ST_Length(
                ST_LineSubstring(
                    %s::geography, 
                    %s, 
                    %s
                )::geography
            )
        """

        params = [self.route, fraction_start, fraction_end]
        meters = self._execute_sql(sql=sql, params=params)[0][0]
        miles = meters_to_miles(meters=meters)

        # Cache the miles
        self._leg_cache[key] = miles

        return miles
    
    def _get_candidate_gas_stations(self):
        buffer = miles_to_meters(self.gas_station_buffer_miles)

        sql = """
            WITH route AS (SELECT ST_GeomFromText(%s, 4326)::geometry AS path),
                stations AS (
                    SELECT gs.id, gs.name, gs.price, gs.point,
                        ST_Distance(gs.point::geography, ST_ClosestPoint(route.path::geometry, gs.point::geometry)::geography) AS distance_meters,
                        ST_LineLocatePoint(route.path::geometry, ST_ClosestPoint(route.path::geometry, gs.point::geometry)) AS fraction
                    FROM geoapp_gasstation gs, route
                    WHERE ST_DWithin(gs.point::geography, route.path::geography, %s)
                )
            SELECT id, name, price, ST_AsText(point), distance_meters, fraction
            FROM stations
            ORDER BY fraction;
        """

        params = [self.route, buffer]
        rows = self._execute_sql(sql=sql, params=params)
        candidates = []

        for r in rows:
            id, name, price, point, distance_meters, fraction = r
            candidates.append({
                'id': id,
                'name': name,
                'price_per_gallon': float(price),
                'distance_miles': meters_to_miles(distance_meters),
                'fraction': float(fraction),
                'point': GEOSGeometry(point)
            })
        return candidates
    
    def _farthest_reachable_gas_station(self, points):
        # Add starting point
        path = [points[0]]
        i = 0
        id_to_index = {point['id']: idx for idx, point in enumerate(points)}

        while True:
            current_gas_station = path[-1]
            current_gas_station_idx = id_to_index[current_gas_station['id']]
            best_j = None
            
            for j in range(current_gas_station_idx + 1, len(points)):
                next_gas_station = points[j]
                leg = self._leg_distance_miles(current_gas_station['fraction'], next_gas_station['fraction'])

                detour = 0.0
                if next_gas_station['kind'] == 'station':
                    detour = next_gas_station['distance_miles'] * 2 

                if leg + detour > self.safety_range:
                    break

                best_j = j

            if best_j is None:
                raise RuntimeError('No reachable gas stations.')
            
            path.append(points[best_j])
            if points[best_j]['kind'] == 'end':
                break

        return path
    
    def _calculate_fuel_left_and_cost(self, path):
        full_tank = self.full_tank_gallons
        fuel_left = full_tank
        total_cost = 0.0
        states = []
        last = None
        for point in path:
            if point['kind'] == 'start':
                states.append({
                    'fuel_left': fuel_left,
                    'cost': total_cost
                })
                last = point
                continue

            leg = self._leg_distance_miles(last['fraction'], point['fraction'])
            detour = 0.0
            if point['kind'] == 'station':
                detour = point['distance_miles'] * 2

            required_fuel = (leg + detour) / MILES_PER_GALLON
            
            if required_fuel > fuel_left:
                raise RuntimeError(f"Cannot reach {point['name']}.")
            
            fuel_left -= required_fuel

            if point['kind'] == 'station':
                price = point['price_per_gallon']
                if price is None:
                    raise RuntimeError(f"{point['name']} missing price.")
                gallons_bought = full_tank - fuel_left
                total_cost += gallons_bought * price
                fuel_left = full_tank

            states.append({
                'fuel_left': fuel_left,
                'cost': total_cost
            })
            last = point
        return states
    
    def _simulate_drive_and_refuel(self, from_point, to_point, fuel_left):
        full_tank = self.full_tank_gallons
        cost_paid = 0.0

        leg = self._leg_distance_miles(from_point['fraction'], to_point['fraction'])
        detour = 0.0
        if to_point['kind'] == 'station':
            detour = to_point['distance_miles'] * 2
        needed_gallons = (leg + detour) / MILES_PER_GALLON

        if needed_gallons > fuel_left:
            return False, fuel_left, cost_paid
        
        fuel_left -= needed_gallons

        if to_point['kind'] == 'station':
            price = to_point['price_per_gallon']
            if price is None:
                return False, fuel_left, cost_paid
            gallons_bought = full_tank - fuel_left
            cost_paid = gallons_bought * price + self.stop_penalty
            fuel_left = full_tank

        return True, fuel_left, cost_paid

    def _optimize_price_gas_station(self, points):
        path = self._farthest_reachable_gas_station(points=points)
        
        try:
            states = self._calculate_fuel_left_and_cost(path=path)
        except RuntimeError:
            RuntimeError('Error, check inital path.')
        
        while True:
            improved =  False
            states = self._calculate_fuel_left_and_cost(path=path)
            best_improvement = 0.0
            best_new_path = None

            for i in range(len(path) - 1):
                prev_point = path[i]
                next_point = path[i + 1]
                prev_state = states[i]

                candidates = []

                for candidate in points:
                    if candidate['kind'] == 'station' and prev_point['fraction'] < candidate['fraction'] < next_point['fraction']:
                        candidates.append(candidate)
                
                candidates.sort(key=lambda candidate: candidate['price_per_gallon'])
                candidates = candidates[: self.limit_search]

                # prev_point -> next_point
                old_simulate_success, _, old_cost = self._simulate_drive_and_refuel(prev_point, next_point, prev_state['fuel_left'])
                if not old_simulate_success:
                    continue
                
                # loop through candidate to get the best gas station
                for candidate in candidates:
                    # prev_point -> candidate
                    success_simulate_to_candidate, fuel_after_reaching_candidate, cost_after_candidate = self._simulate_drive_and_refuel(prev_point, candidate, prev_state['fuel_left'])
                    if not success_simulate_to_candidate:
                        continue 
                    
                    # candidate -> next point
                    success_simulate_from_candidate, _, cost_after_next_point = self._simulate_drive_and_refuel(candidate, next_point, fuel_after_reaching_candidate)
                    if not success_simulate_from_candidate:
                        continue

                    new_cost = cost_after_candidate + cost_after_next_point

                    delta = old_cost - new_cost

                    if delta > best_improvement:
                        candidate_path = path[:i+1] + [candidate] + path[i+1:]
                        best_improvement = delta
                        best_new_path = candidate_path

                # try to replace next_point to a cheapest point
                if next_point['kind'] == 'station':
                    for candidate in candidates:

                        if candidate['id'] == next_point['id']:
                            continue
                        
                        # current_point -> next_point -> successor_point
                        successor = path[i + 2] if i + 2 < len(path) else None

                        # prev_point -> next_point
                        old_success_after_candidate, old_fuel_after_candidate, old_cost_after_candidate = self._simulate_drive_and_refuel(prev_point, next_point, prev_state['fuel_left'])

                        if not old_success_after_candidate:
                            continue
                        
                        # next_point -> successor
                        if successor:
                            old_success_after_successor, _, old_cost_after_successor = self._simulate_drive_and_refuel(next_point, successor, old_fuel_after_candidate)
                            if not old_success_after_successor:
                                continue
                            old_cost = old_cost_after_candidate + old_cost_after_successor
                        else:
                            old_cost = old_cost_after_candidate

                        # prev_point -> candidate
                        success_after_candidate, fuel_after_candidate, cost_after_candidate = self._simulate_drive_and_refuel(prev_point, candidate, prev_state['fuel_left'])
                        if not success_after_candidate:
                            continue

                        # candidate -> successor
                        if successor:
                            success_after_successor, _, cost_after_successor = self._simulate_drive_and_refuel(candidate, successor, fuel_after_candidate)
                            if not success_after_successor:
                                continue
                            new_cost = cost_after_candidate + cost_after_successor
                        else:
                            new_cost = cost_after_candidate
                        
                        delta =  old_cost - new_cost
                        if delta > best_improvement:
                            candidate_path = path.copy()
                            candidate_path[i + 1] = candidate
                            try:
                                states = self._calculate_fuel_left_and_cost(path=candidate_path)
                            except RuntimeError:
                                continue
                            best_improvement = delta
                            best_new_path = candidate_path

            if best_new_path and best_improvement > 0:
                path = best_new_path
                states = self._calculate_fuel_left_and_cost(path=path)
                total_cost = states[-1]["cost"]
                improved = True

            if not improved:
                break  # no further improvement
        
        total_cost = states[-1]["cost"]
        return {
            'path': path,
            'total_cost': total_cost
        }

    def start(self):
        start_fraction = 0.0
        end_fraction = 1.0

        # Create start point        
        points = [{
            'kind': 'start',
            'id': 'A',
            'name': 'Starting point',
            'fraction': start_fraction,
            'price_per_gallon': None,
            'distance_miles': 0.0,
            'point': self.point_a
        }]

        # Check if distance more than safety range
        if self.distance > self.safety_range:
            
            # Get all candidates
            candidates = self._get_candidate_gas_stations()

            for candidate in candidates:

                points.append({
                    'kind': 'station',
                    'id': candidate['id'],
                    'name': candidate['name'],
                    'fraction': candidate['fraction'],
                    'price_per_gallon': candidate['price_per_gallon'],
                    'distance_miles': candidate['distance_miles'],
                    'point': candidate['point']
                })
        
        points.append({
            'kind': 'end',
            'id': 'B',
            'name': 'Ending point',
            'fraction': end_fraction,
            'price_per_gallon': None,
            'distance_miles': None,
            'point': self.point_b
        })

        points = sorted(points, key=lambda point: point['fraction'])

        path = self._optimize_price_gas_station(points=points)

        stops = []
        total_detour = 0.0

        for idx, point in enumerate(path['path']):
            if point['kind'] == 'start':
                stops.append({
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [self.point_a.x, self.point_a.y],
                    },
                    'properties': {
                        'kind': 'start',
                        'name': 'Starting point'
                    }
                })
            if point['kind'] == 'station':
                detour = point['distance_miles'] * 2
                total_detour += detour
                stops.append({
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [point['point'].x, point['point'].y],
                    },
                    'properties': {
                        'kind': 'gas_station',
                        'name': point['name'],
                        'price_per_gallon': point['price_per_gallon'],
                        'distance_miles': round(point['distance_miles'], 2),
                        'leg_index': idx
                    }
                })
            if point['kind'] == 'end':
                stops.append({
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [self.point_b.x, self.point_b.y],
                    },
                    'properties': {
                        'kind': 'end',
                        'name': 'Ending point'
                    }
                })

        return {
            'stops': stops,
            'total_cost': path['total_cost'],
            'total_distance_miles': self.distance + round(total_detour, 2),
        }   