#!/usr/bin/env python3
"""
Day 18: Out of This World - Real-Time Satellite Orbit Visualization
Standalone script to generate HTML maps directly without Jupyter.

This script produces:
1. day18-satellite-tracker.html - ISS real-time tracker with ground track
2. day18-satellite-constellations.html - Multi-constellation satellite map
3. day18-starlink-constellation.html - Starlink constellation sample

Usage:
    python generate_maps.py

Requirements:
    pip install -r requirements.txt
"""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import folium
import numpy as np
import pandas as pd
import requests
from skyfield.api import EarthSatellite, load, wgs84

# Suppress warnings
import warnings
warnings.filterwarnings('ignore')


def setup_output_dir():
    """Create outputs directory if it doesn't exist."""
    output_dir = Path(__file__).parent / "outputs"
    output_dir.mkdir(exist_ok=True)
    return output_dir


def setup_data_dir():
    """Create data directory if it doesn't exist."""
    data_dir = Path(__file__).parent / "data"
    data_dir.mkdir(exist_ok=True)
    return data_dir


def fetch_iss_position():
    """Fetch current ISS position from wheretheiss.at API."""
    print("\nFetching current ISS position from wheretheiss.at API...")
    API_URL = 'https://api.wheretheiss.at/v1/satellites/25544'
    
    try:
        response = requests.get(API_URL, timeout=10)
        response.raise_for_status()
        iss_position = response.json()
        print("✓ Successfully fetched ISS position")
    except Exception as e:
        print(f"⚠️ API request failed: {e}")
        print("Using fallback data...")
        iss_position = {
            'name': 'iss',
            'id': 25544,
            'latitude': 51.6432,
            'longitude': -47.8589,
            'altitude': 408.8,
            'velocity': 27600,
            'visibility': 'daylight',
            'timestamp': int(datetime.now(tz=timezone.utc).timestamp())
        }
    
    print(f"  Latitude:   {iss_position['latitude']:.4f}°")
    print(f"  Longitude:  {iss_position['longitude']:.4f}°")
    print(f"  Altitude:   {iss_position['altitude']:.1f} km")
    print(f"  Velocity:   {iss_position['velocity']:.0f} km/h")
    
    return iss_position


def load_tle_data(data_dir):
    """Load TLE data from CelesTrak."""
    print("\nLoading orbital data from CelesTrak...")
    ts = load.timescale()
    
    satellites = {}
    
    # Define TLE sources
    tle_sources = {
        'stations': ('https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle', 'stations.tle'),
        'gps': ('https://celestrak.org/NORAD/elements/gp.php?GROUP=gps-ops&FORMAT=tle', 'gps-ops.tle'),
        'noaa': ('https://celestrak.org/NORAD/elements/gp.php?GROUP=noaa&FORMAT=tle', 'noaa.tle'),
        'iridium': ('https://celestrak.org/NORAD/elements/gp.php?GROUP=iridium&FORMAT=tle', 'iridium.tle'),
        'starlink': ('https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle', 'starlink.tle'),
    }
    
    for name, (url, filename) in tle_sources.items():
        try:
            filepath = data_dir / filename
            sats = load.tle_file(url, filename=str(filepath))
            satellites[name] = sats
            print(f"✓ Loaded {len(sats)} {name} satellites")
        except Exception as e:
            print(f"⚠️ Failed to load {name} TLE: {e}")
            satellites[name] = []
    
    # Find ISS
    iss_satellite = None
    for sat in satellites.get('stations', []):
        if 'ISS' in sat.name.upper() or sat.model.satnum == 25544:
            iss_satellite = sat
            break
    
    if iss_satellite:
        print(f"\n✓ Found ISS satellite: {iss_satellite.name}")
        print(f"  NORAD Catalog Number: {iss_satellite.model.satnum}")
    else:
        print("⚠️ ISS not found in TLE data")
    
    return ts, satellites, iss_satellite


def compute_ground_track(ts, iss_satellite, iss_position, minutes=180):
    """Compute ISS ground track for the next N minutes."""
    print(f"\nComputing ISS ground track for next {minutes} minutes...")
    
    ground_track = []
    minutes_ahead = np.arange(0, minutes + 1, 2)  # 2-minute intervals
    
    for m in minutes_ahead:
        future_time = ts.from_datetime(
            datetime.fromtimestamp(iss_position['timestamp'], tz=timezone.utc) + timedelta(minutes=float(m))
        )
        geocentric = iss_satellite.at(future_time)
        subpoint = geocentric.subpoint()
        
        ground_track.append({
            'latitude': subpoint.latitude.degrees,
            'longitude': subpoint.longitude.degrees,
            'altitude': subpoint.elevation.km,
            'time_offset_minutes': m,
            'time': datetime.fromtimestamp(iss_position['timestamp'], tz=timezone.utc) + timedelta(minutes=float(m))
        })
    
    gt_df = pd.DataFrame(ground_track)
    print(f"✓ Computed {len(gt_df)} ground track points")
    
    return gt_df


def create_iss_tracker_map(iss_position, gt_df, output_dir):
    """Create the ISS tracker map with ground track."""
    print("\nCreating ISS tracker map...")
    
    m = folium.Map(
        location=[iss_position['latitude'], iss_position['longitude']],
        zoom_start=4,
        tiles='OpenStreetMap',
        prefer_canvas=True,
        max_bounds=True
    )
    
    # Add ground track
    if len(gt_df) > 0:
        track_coords = list(zip(gt_df['latitude'], gt_df['longitude']))
        
        folium.PolyLine(
            locations=track_coords,
            color='#3498db',
            weight=3,
            opacity=0.7,
            popup='ISS Ground Track (next 180 minutes)',
            dash_array='5, 5'
        ).add_to(m)
        
        # Add time markers every 30 minutes
        for idx in range(0, len(gt_df), 15):
            row = gt_df.iloc[idx]
            time_val = row['time']
            if hasattr(time_val, 'strftime'):
                time_str = time_val.strftime('%H:%M UTC')
            else:
                time_str = pd.to_datetime(time_val).strftime('%H:%M UTC')
            
            folium.CircleMarker(
                location=[row['latitude'], row['longitude']],
                radius=5,
                popup=f"{time_str}<br>Altitude: {row['altitude']:.0f} km",
                color='#2c3e50',
                fill=True,
                fillColor='#3498db',
                fillOpacity=0.7,
                weight=2
            ).add_to(m)
            
            folium.Marker(
                location=[row['latitude'], row['longitude']],
                popup=time_str,
                icon=folium.DivIcon(html=f'''<div style="font-size: 10px; color: #2c3e50; font-weight: bold;
                                                background: white; padding: 2px 5px; border-radius: 3px;">{time_str}</div>''')
            ).add_to(m)
    
    # Add current ISS position
    folium.Marker(
        location=[iss_position['latitude'], iss_position['longitude']],
        popup=folium.Popup(
            f"""<b>International Space Station</b><br>
            Latitude: {iss_position['latitude']:.4f}°<br>
            Longitude: {iss_position['longitude']:.4f}°<br>
            Altitude: {iss_position['altitude']:.1f} km<br>
            Velocity: {iss_position['velocity']:.0f} km/h<br>
            Visibility: {iss_position.get('visibility', 'unknown')}<br>
            Updated: {datetime.fromtimestamp(iss_position['timestamp'], tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
            """,
            max_width=300
        ),
        icon=folium.Icon(color='red', icon='star', prefix='fa'),
        tooltip='ISS - Current Position'
    ).add_to(m)
    
    # Add legend
    legend_html = '''
<div style="position: fixed; 
            bottom: 50px; right: 50px; width: 250px; height: auto; 
            background-color: white; border:2px solid grey; z-index:9999; 
            font-size:12px; padding: 10px; border-radius: 5px;">
    <b>ISS Real-Time Tracker</b><br><br>
    <i style="background:#e74c3c; width: 12px; height: 12px; display: inline-block; border-radius: 50%;"></i> Current Position<br>
    <i style="background:#3498db; width: 30px; height: 3px; display: inline-block; margin-right: 5px;"></i> Ground Track<br>
    <i style="background:#3498db; width: 8px; height: 8px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> Time Markers<br><br>
    <small><b>Note:</b> Ground track shows the next 3 orbits (180 min)<br>
    Time markers every 30 minutes<br>
    Data: Real-time API + CelesTrak TLE<br>
    Updated: {}</small>
</div>
'''.format(datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))
    
    m.get_root().html.add_child(folium.Element(legend_html))
    
    # Add title
    title_html = '''
<div style="position: fixed; 
            top: 10px; left: 50px; width: 400px; 
            background-color: white; border:2px solid grey; z-index:9999; 
            font-size:14px; padding: 10px; border-radius: 5px; font-weight: bold;">
    International Space Station (ISS) Tracker<br>
    <small style="font-weight: normal;">Day 18: #30DayMapChallenge - Out of This World</small>
</div>
'''
    m.get_root().html.add_child(folium.Element(title_html))
    
    # Save map
    output_path = output_dir / 'day18-satellite-tracker.html'
    m.save(str(output_path))
    file_size = output_path.stat().st_size / 1024
    print(f"✓ Saved ISS tracker map to {output_path} ({file_size:.1f} KB)")
    
    return output_path


def compute_constellation_positions(ts, satellites, iss_position):
    """Compute current positions for sample satellites from each constellation."""
    print("\nComputing positions for satellite constellations...")
    
    constellation_data = []
    current_time = ts.from_datetime(
        datetime.fromtimestamp(iss_position['timestamp'], tz=timezone.utc)
    )
    
    # Sample satellites from each constellation
    samples = {
        'GPS': (satellites.get('gps', [])[:5], '#3498db'),
        'NOAA': (satellites.get('noaa', [])[:3], '#2ecc71'),
        'Iridium': (satellites.get('iridium', [])[:5], '#f39c12'),
        'Starlink': (satellites.get('starlink', [])[:20], '#00ff00'),
    }
    
    for constellation, (sat_list, color) in samples.items():
        for sat in sat_list:
            try:
                geocentric = sat.at(current_time)
                subpoint = geocentric.subpoint()
                constellation_data.append({
                    'name': sat.name,
                    'constellation': constellation,
                    'latitude': subpoint.latitude.degrees,
                    'longitude': subpoint.longitude.degrees,
                    'altitude': subpoint.elevation.km,
                    'norad_id': sat.model.satnum,
                    'color': color
                })
            except:
                pass
    
    const_df = pd.DataFrame(constellation_data)
    print(f"✓ Computed positions for {len(const_df)} satellites")
    
    return const_df


def create_constellation_map(iss_position, const_df, output_dir):
    """Create the multi-constellation satellite map."""
    print("\nCreating constellation map...")
    
    m_global = folium.Map(
        location=[20, 0],
        zoom_start=2,
        tiles='OpenStreetMap',
        prefer_canvas=True
    )
    
    constellation_colors = {
        'ISS': '#e74c3c',
        'GPS': '#3498db',
        'NOAA': '#2ecc71',
        'Iridium': '#f39c12',
        'Starlink': '#00ff00',
    }
    
    # Add ISS
    folium.Marker(
        location=[iss_position['latitude'], iss_position['longitude']],
        popup='International Space Station (ISS)',
        icon=folium.Icon(color='red', icon='star', prefix='fa'),
        tooltip='ISS'
    ).add_to(m_global)
    
    # Add constellation satellites
    for idx, row in const_df.iterrows():
        color = constellation_colors.get(row['constellation'], '#95a5a6')
        
        folium.CircleMarker(
            location=[row['latitude'], row['longitude']],
            radius=4,
            popup=f"{row['name']}<br>Alt: {row['altitude']:.0f} km",
            color=color,
            fill=True,
            fillColor=color,
            fillOpacity=0.7,
            weight=1,
            opacity=0.8
        ).add_to(m_global)
    
    # Add legend
    legend_html = '''
<div style="position: fixed; 
            bottom: 50px; right: 50px; width: 200px; height: auto; 
            background-color: white; border:2px solid grey; z-index:9999; 
            font-size:12px; padding: 10px; border-radius: 5px;">
    <b>Active Satellites</b><br><br>
    <i style="background:#e74c3c; width: 10px; height: 10px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> ISS<br>
    <i style="background:#3498db; width: 8px; height: 8px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> GPS<br>
    <i style="background:#2ecc71; width: 8px; height: 8px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> NOAA<br>
    <i style="background:#f39c12; width: 8px; height: 8px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> Iridium<br>
    <i style="background:#00ff00; width: 8px; height: 8px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> Starlink<br><br>
    <small>Position snapshot at {}<br>
    Data: CelesTrak</small>
</div>
'''.format(datetime.now(tz=timezone.utc).strftime('%H:%M UTC'))
    
    m_global.get_root().html.add_child(folium.Element(legend_html))
    
    # Add title
    title_html = '''
<div style="position: fixed; 
            top: 10px; left: 50px; width: 400px; 
            background-color: white; border:2px solid grey; z-index:9999; 
            font-size:14px; padding: 10px; border-radius: 5px; font-weight: bold;">
    Active Satellite Constellations<br>
    <small style="font-weight: normal;">GPS, NOAA, Iridium, Starlink, and ISS</small>
</div>
'''
    m_global.get_root().html.add_child(folium.Element(title_html))
    
    # Save map
    output_path = output_dir / 'day18-satellite-constellations.html'
    m_global.save(str(output_path))
    file_size = output_path.stat().st_size / 1024
    print(f"✓ Saved constellation map to {output_path} ({file_size:.1f} KB)")
    
    return output_path


def create_starlink_map(ts, satellites, iss_position, output_dir):
    """Create the Starlink constellation map."""
    print("\nCreating Starlink constellation map...")
    
    starlink_sats = satellites.get('starlink', [])
    if not starlink_sats:
        print("⚠️ No Starlink satellites available")
        return None
    
    starlink_data = []
    current_time = ts.from_datetime(
        datetime.fromtimestamp(iss_position['timestamp'], tz=timezone.utc)
    )
    
    # Sample 100 Starlink satellites
    for sat in starlink_sats[:100]:
        try:
            geocentric = sat.at(current_time)
            subpoint = geocentric.subpoint()
            starlink_data.append({
                'name': sat.name,
                'latitude': subpoint.latitude.degrees,
                'longitude': subpoint.longitude.degrees,
                'altitude': subpoint.elevation.km,
                'norad_id': sat.model.satnum
            })
        except:
            pass
    
    starlink_df = pd.DataFrame(starlink_data)
    print(f"✓ Computed positions for {len(starlink_df)} Starlink satellites")
    
    # Create map
    m_starlink = folium.Map(
        location=[20, 0],
        zoom_start=2,
        tiles='OpenStreetMap',
        prefer_canvas=True
    )
    
    for idx, row in starlink_df.iterrows():
        folium.CircleMarker(
            location=[row['latitude'], row['longitude']],
            radius=3,
            popup=f"{row['name']}<br>Alt: {row['altitude']:.0f} km<br>NORAD: {row['norad_id']}",
            color='#00ff00',
            fill=True,
            fillColor='#00ff00',
            fillOpacity=0.6,
            weight=1,
            opacity=0.7
        ).add_to(m_starlink)
    
    # Add legend
    total_starlink = len(starlink_sats)
    legend_starlink = f'''
<div style="position: fixed; 
            bottom: 50px; right: 50px; width: 250px; height: auto; 
            background-color: white; border:2px solid grey; z-index:9999; 
            font-size:12px; padding: 10px; border-radius: 5px;">
    <b>Starlink Constellation</b><br><br>
    <i style="background:#00ff00; width: 8px; height: 8px; display: inline-block; border-radius: 50%; margin-right: 5px;"></i> Starlink Satellite<br><br>
    <small>Showing 100 of ~{total_starlink:,} active satellites<br>
    Position snapshot at {datetime.now(tz=timezone.utc).strftime('%H:%M UTC')}<br>
    Data: CelesTrak</small>
</div>
'''
    
    m_starlink.get_root().html.add_child(folium.Element(legend_starlink))
    
    # Add title
    title_starlink = f'''
<div style="position: fixed; 
            top: 10px; left: 50px; width: 400px; 
            background-color: white; border:2px solid grey; z-index:9999; 
            font-size:14px; padding: 10px; border-radius: 5px; font-weight: bold;">
    Starlink Satellite Constellation<br>
    <small style="font-weight: normal;">Sample of 100 satellites from ~{total_starlink:,} active</small>
</div>
'''
    m_starlink.get_root().html.add_child(folium.Element(title_starlink))
    
    # Save map
    output_path = output_dir / 'day18-starlink-constellation.html'
    m_starlink.save(str(output_path))
    file_size = output_path.stat().st_size / 1024
    print(f"✓ Saved Starlink map to {output_path} ({file_size:.1f} KB)")
    
    return output_path


def print_statistics(satellites, iss_satellite):
    """Print summary statistics."""
    print("\n" + "="*70)
    print("SATELLITE CONSTELLATION STATISTICS")
    print("="*70)
    
    if iss_satellite:
        print(f"\nISS ({iss_satellite.name}):")
        print(f"  NORAD ID: {iss_satellite.model.satnum}")
        print(f"  Inclination: {np.degrees(iss_satellite.model.inclo):.2f}°")
        print(f"  Eccentricity: {iss_satellite.model.ecco:.6f}")
    
    print(f"\nConstellation counts:")
    for name, sats in satellites.items():
        print(f"  {name.capitalize():12s}: {len(sats):,} satellites")
    
    total = sum(len(sats) for sats in satellites.values())
    print(f"\n  Total loaded: {total:,} satellites")


def main():
    """Main entry point."""
    print("="*70)
    print("Day 18: Out of This World - Satellite Orbit Visualization")
    print("Generating HTML maps...")
    print("="*70)
    
    output_dir = setup_output_dir()
    data_dir = setup_data_dir()
    
    # Fetch ISS position
    iss_position = fetch_iss_position()
    
    # Load TLE data
    ts, satellites, iss_satellite = load_tle_data(data_dir)
    
    if not iss_satellite:
        print("⚠️ Cannot proceed without ISS satellite data")
        return
    
    # Compute ground track
    gt_df = compute_ground_track(ts, iss_satellite, iss_position)
    
    # Create ISS tracker map
    create_iss_tracker_map(iss_position, gt_df, output_dir)
    
    # Compute constellation positions
    const_df = compute_constellation_positions(ts, satellites, iss_position)
    
    # Create constellation map
    create_constellation_map(iss_position, const_df, output_dir)
    
    # Create Starlink map
    create_starlink_map(ts, satellites, iss_position, output_dir)
    
    # Print statistics
    print_statistics(satellites, iss_satellite)
    
    print("\n" + "="*70)
    print("✓ Day 18 map generation complete!")
    print("="*70)
    print(f"\nOutput files:")
    print(f"  1. {output_dir / 'day18-satellite-tracker.html'}")
    print(f"  2. {output_dir / 'day18-satellite-constellations.html'}")
    print(f"  3. {output_dir / 'day18-starlink-constellation.html'}")


if __name__ == '__main__':
    main()

