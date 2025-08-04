from rest_framework import serializers

class PointFeatureSerializer(serializers.Serializer):
    type = serializers.CharField(default='Feature')
    geometry = serializers.DictField()
    properties = serializers.DictField()

class RouteTravelSerializer(serializers.Serializer):
    route = serializers.DictField()
    stops = serializers.ListField(child=PointFeatureSerializer())
    total_cost = serializers.FloatField()
    total_distance_miles = serializers.FloatField()