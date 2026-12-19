import os,boto3
from decimal import Decimal
from core.grounds import GROUNDS
t=boto3.resource("dynamodb").Table(os.environ["TABLE"])
for i,g in enumerate(GROUNDS):
 t.put_item(Item={"pk":"GROUND","sk":str(i),"name":g["name"],"lat":Decimal(str(g["lat"])),"lon":Decimal(str(g["lon"]))})
for h in range(24):
 v=115+65*max(0,1-abs(h-7)/4)+50*max(0,1-abs(h-22)/5)-35*max(0,1-abs(h-15)/5)
 t.put_item(Item={"pk":"HIST","sk":f"{h:02d}","hour":h,"pm25":Decimal(str(round(v,1)))})
print("Seeded grounds and hourly profile.")
