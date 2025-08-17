# listings/serializers.py

from rest_framework import serializers
from .models import Listing, Booking, Review
from django.contrib.auth import get_user_model

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name']

class ListingSerializer(serializers.ModelSerializer):
    # Use a nested serializer to show host details instead of just an ID.
    host = UserSerializer(read_only=True)

    class Meta:
        model = Listing
        fields = [
            'id', 'host', 'title', 'description', 
            'address', 'price_per_night', 'created_at'
        ]

class BookingSerializer(serializers.ModelSerializer):
    # For read operations, show details. For write operations, just take IDs.
    guest = UserSerializer(read_only=True)
    listing = ListingSerializer(read_only=True)
    
    # These fields will be used for creating/updating a booking.
    guest_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='guest', write_only=True
    )
    listing_id = serializers.PrimaryKeyRelatedField(
        queryset=Listing.objects.all(), source='listing', write_only=True
    )

    class Meta:
        model = Booking
        fields = [
            'id', 'guest', 'listing', 'start_date', 'end_date', 
            'status', 'created_at', 'guest_id', 'listing_id'
        ]