import json
import os
import time
import boto3

dynamodb = boto3.resource("dynamodb")
sns = boto3.client("sns")

TABLE_NAME = os.environ["TRIPS_TABLE"]
ALERT_TOPIC_ARN = os.environ.get("ALERT_TOPIC_ARN", "")

BACKUP_TRAINS = {
    "NDLS-BPL": [
        {"train_no": "12002", "name": "Shatabdi Express", "dep": "06:00", "platform": "1"},
        {"train_no": "12616", "name": "GT Express", "dep": "16:10", "platform": "5"},
    ],
    "HWH-VSKP": [
        {"train_no": "12841", "name": "Coromandel Express", "dep": "15:20", "platform": "23"},
        {"train_no": "12863", "name": "SMVB Express", "dep": "20:35", "platform": "17"},
    ],
}


def calculate_risk(trip):
    layover = int(trip.get("scheduled_layover_mins", 45))
    delay = int(trip.get("leg1_delay_mins", 0))
    transfer_time = int(trip.get("platform_change_mins", 15))
    update_age = int(trip.get("last_update_age_mins", 0))

    # Patchy fog updates add uncertainty: +2 mins buffer per 10 mins of stale data (capped at 30)
    fog_uncertainty = min(30, (update_age // 10) * 2)
    effective_buffer = layover - delay - transfer_time - fog_uncertainty

    if effective_buffer < 0:
        return "CRITICAL", effective_buffer, fog_uncertainty
    elif effective_buffer < 20:
        return "AT_RISK", effective_buffer, fog_uncertainty
    return "SAFE", effective_buffer, fog_uncertainty


def lambda_handler(event, context):
    table = dynamodb.Table(TABLE_NAME)
    trips = table.scan().get("Items", [])
    alerts_sent = 0

    for trip in trips:
        status, buffer_mins, fog_uncertainty = calculate_risk(trip)
        prev_status = trip.get("risk_status", "SAFE")

        table.update_item(
            Key={"trip_id": trip["trip_id"]},
            UpdateExpression="SET risk_status = :s, effective_buffer = :b, fog_uncertainty = :u, last_checked = :t",
            ExpressionAttributeValues={
                ":s": status,
                ":b": buffer_mins,
                ":u": fog_uncertainty,
                ":t": int(time.time()),
            },
        )

        if status in ("AT_RISK", "CRITICAL") and status != prev_status and ALERT_TOPIC_ARN:
            route_key = trip.get("leg2_route", "NDLS-BPL")
            backups = BACKUP_TRAINS.get(route_key, [])
            backup_text = (
                f"Next backup: {backups[0]['train_no']} ({backups[0]['name']}) at {backups[0]['dep']} (PF {backups[0]['platform']})"
                if backups
                else "Check station enquiry for next available service."
            )

            msg = (
                f"[Fog Mode Alert - {status}]\n"
                f"Trip: {trip.get('trip_name', trip['trip_id'])}\n"
                f"Leg 1 Delay: {trip.get('leg1_delay_mins', 0)} mins\n"
                f"Patchy Data Buffer: +{fog_uncertainty} mins\n"
                f"Effective Transfer Buffer: {buffer_mins} mins\n"
                f"{backup_text}"
            )
            sns.publish(
                TopicArn=ALERT_TOPIC_ARN,
                Subject=f"Fog Mode: Connection {status}!",
                Message=msg,
            )
            alerts_sent += 1

    return {
        "statusCode": 200,
        "body": json.dumps({"checked": len(trips), "alerts_sent": alerts_sent}),
    }
