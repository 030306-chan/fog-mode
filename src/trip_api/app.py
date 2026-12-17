import json
import os
import time
import uuid
from decimal import Decimal
import boto3

dynamodb = boto3.resource("dynamodb")
TABLE_NAME = os.environ["TRIPS_TABLE"]


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def response(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": json.dumps(body, cls=DecimalEncoder),
    }


def calculate_risk(layover, delay, transfer_time, update_age):
    fog_uncertainty = min(30, (update_age // 10) * 2)
    effective_buffer = layover - delay - transfer_time - fog_uncertainty
    if effective_buffer < 0:
        status = "CRITICAL"
    elif effective_buffer < 20:
        status = "AT_RISK"
    else:
        status = "SAFE"
    return status, effective_buffer, fog_uncertainty


def lambda_handler(event, context):
    method = event.get("httpMethod", "")
    path = event.get("path", "")
    table = dynamodb.Table(TABLE_NAME)

    if method == "OPTIONS":
        return response(200, {"ok": True})

    if method == "GET" and path.endswith("/trips"):
        items = table.scan().get("Items", [])
        return response(200, {"trips": items})

    if method == "POST" and path.endswith("/trips"):
        body = json.loads(event.get("body") or "{}")
        layover = int(body.get("scheduled_layover_mins", 45))
        delay = int(body.get("leg1_delay_mins", 0))
        transfer = int(body.get("platform_change_mins", 15))
        age = int(body.get("last_update_age_mins", 0))
        status, buffer_mins, fog_u = calculate_risk(layover, delay, transfer, age)

        item = {
            "trip_id": str(uuid.uuid4())[:8],
            "trip_name": body.get("trip_name", "Winter Express Connection"),
            "leg2_route": body.get("leg2_route", "NDLS-BPL"),
            "scheduled_layover_mins": layover,
            "leg1_delay_mins": delay,
            "platform_change_mins": transfer,
            "last_update_age_mins": age,
            "risk_status": status,
            "effective_buffer": buffer_mins,
            "fog_uncertainty": fog_u,
            "last_checked": int(time.time()),
        }
        table.put_item(Item=item)
        return response(201, item)

    if method == "POST" and "/simulate" in path:
        body = json.loads(event.get("body") or "{}")
        trip_id = body.get("trip_id")
        if not trip_id:
            return response(400, {"error": "trip_id required"})

        res = table.get_item(Key={"trip_id": trip_id})
        trip = res.get("Item")
        if not trip:
            return response(404, {"error": "Trip not found"})

        new_delay = int(body.get("leg1_delay_mins", trip.get("leg1_delay_mins", 0)))
        new_age = int(body.get("last_update_age_mins", trip.get("last_update_age_mins", 0)))
        status, buffer_mins, fog_u = calculate_risk(
            int(trip.get("scheduled_layover_mins", 45)),
            new_delay,
            int(trip.get("platform_change_mins", 15)),
            new_age,
        )

        table.update_item(
            Key={"trip_id": trip_id},
            UpdateExpression=(
                "SET leg1_delay_mins = :d, last_update_age_mins = :a, "
                "risk_status = :s, effective_buffer = :b, fog_uncertainty = :u, last_checked = :t"
            ),
            ExpressionAttributeValues={
                ":d": new_delay,
                ":a": new_age,
                ":s": status,
                ":b": buffer_mins,
                ":u": fog_u,
                ":t": int(time.time()),
            },
        )
        trip.update({
            "leg1_delay_mins": new_delay,
            "last_update_age_mins": new_age,
            "risk_status": status,
            "effective_buffer": buffer_mins,
            "fog_uncertainty": fog_u,
        })
        return response(200, trip)

    return response(404, {"error": "Route not found"})
