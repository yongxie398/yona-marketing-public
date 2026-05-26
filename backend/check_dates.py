from datetime import datetime, timedelta

now = datetime.now()
print('Current local time:', now)
print('Weekday:', now.weekday())  # 0=Monday, 2=Wednesday

start_date = now - timedelta(days=7)
print('\n7 days ago:', start_date)
print('Start weekday:', start_date.weekday())

print('\nDays in range:')
for i in range(7):
    day = start_date + timedelta(days=i)
    print(f'  Day {i}: {day.strftime("%Y-%m-%d %a")}')
