## How to use?
### Requirements
* PostgreSQL
* [Postgis](https://docs.djangoproject.com/en/3.2/ref/contrib/gis/install/postgis/)
* [Geospatial libraries](https://docs.djangoproject.com/en/3.2/ref/contrib/gis/install/geolibs/)
* [OpenRouteSerivce API key](https://account.heigit.org/login)

### GET method
```text
/api/v1/route/?from=longitude,latitude&to=longitude,latitude
```
Example:
```text
/api/v1/route/?from=-80.19360208132552,25.760610712546786&to=-78.27771802365956,35.58642838249992
```
* do not add another params(for now)

### POST method
```text
/api/v1/route/
```
Post data:
```text
data = {
    "point_a": [longitude, latitude],
    "point_b": [longitude, latitude]
}
```
Example:
```text
data = {
    "point_a": [-80.14857699369463, 26.637712520917717],
    "point_b": [-110.32229010834887, 39.096370707073596]
}
```
* do not add another data(for now)