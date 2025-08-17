# listings/views.py

import requests
import uuid
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status, permissions
from rest_framework.views import APIView
from rest_framework.response import Response
from .models import Booking, Payment
# from .tasks import send_booking_confirmation_email  # We will create this for Celery

class InitiatePaymentView(APIView):
    """
    API view to initiate a payment for a booking via Chapa.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, booking_id):
        booking = get_object_or_404(Booking, id=booking_id, guest=request.user)
        
        # Prevent re-initiating payment for an already completed or pending booking
        if hasattr(booking, 'payment') and booking.payment.status != 'failed':
            return Response(
                {"error": "A payment for this booking is already pending or completed."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Generate a unique transaction reference
        tx_ref = f"booking-{booking.id}-{uuid.uuid4()}"
        
        # Calculate amount (assuming it's stored on the booking or calculated from it)
        # For this example, let's assume a simple calculation.
        duration = (booking.end_date - booking.start_date).days
        amount = duration * booking.listing.price_per_night

        # Chapa API endpoint
        url = "https://api.chapa.co/v1/transaction/initialize"

        # Headers for the request
        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",
            "Content-Type": "application/json"
        }

        # Payload to send to Chapa
        payload = {
            "amount": str(amount),
            "currency": "ETB",
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "tx_ref": tx_ref,
            "callback_url": "https://your-domain.com/api/payment/verify/", # Optional Webhook
            "return_url": f"http://localhost:8000/api/payment/verify/?tx_ref={tx_ref}",
            "customization[title]": f"Payment for {booking.listing.title}",
            "customization[description]": f"Booking from {booking.start_date} to {booking.end_date}"
        }

        try:
            response = requests.post(url, json=payload, headers=headers)
            response.raise_for_status()  # Raise an exception for bad status codes
            data = response.json()

            if data['status'] == 'success':
                # Create or update the payment record in our database
                Payment.objects.update_or_create(
                    booking=booking,
                    defaults={
                        'amount': amount,
                        'transaction_id': tx_ref,
                        'status': 'pending'
                    }
                )
                
                # Return the checkout URL to the frontend
                checkout_url = data['data']['checkout_url']
                return Response({"checkout_url": checkout_url}, status=status.HTTP_200_OK)
            else:
                return Response(
                    {"error": "Failed to initiate payment.", "details": data.get('message')},
                    status=status.HTTP_400_BAD_REQUEST
                )

        except requests.exceptions.RequestException as e:
            return Response({"error": f"An error occurred: {e}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class VerifyPaymentView(APIView):
    """
    API view to verify a payment with Chapa after user is redirected.
    """
    def get(self, request):
        tx_ref = request.query_params.get('tx_ref')
        if not tx_ref:
            return Response({"error": "Transaction reference not found."}, status=status.HTTP_400_BAD_REQUEST)

        # Chapa API verification endpoint
        url = f"https://api.chapa.co/v1/transaction/verify/{tx_ref}"
        headers = {"Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}"}

        try:
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()

            payment = get_object_or_404(Payment, transaction_id=tx_ref)

            if data['status'] == 'success' and data['data']['status'] == 'success':
                # Payment is successful
                payment.status = 'completed'
                payment.save()

                # Update booking status
                booking = payment.booking
                booking.status = 'confirmed'
                booking.save()

                # Trigger background task for confirmation email (Celery)
                # send_booking_confirmation_email.delay(booking.id)

                return Response({"status": "Payment successful and booking confirmed."}, status=status.HTTP_200_OK)
            else:
                # Payment failed or is still pending
                payment.status = 'failed'
                payment.save()
                return Response({"status": "Payment failed or could not be verified."}, status=status.HTTP_400_BAD_REQUEST)

        except requests.exceptions.RequestException as e:
            return Response({"error": f"An error occurred during verification: {e}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)