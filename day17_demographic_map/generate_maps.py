#!/usr/bin/env python3
"""
Day 17: A New Tool - Lonboard + DuckDB Spatial Visualization
Standalone script to generate HTML maps directly without Jupyter.

This script produces:
1. day17-demographic-map.html - Global urban population centers (ScatterplotLayer)
2. day17-density-heatmap.html - Population density heatmap (H3HexagonLayer)

Usage:
    python generate_maps.py

Requirements:
    pip install -r requirements.txt
"""

import os
import sys
from pathlib import Path

import duckdb
import geopandas as gpd
import h3
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from lonboard import H3HexagonLayer, Map, ScatterplotLayer
from shapely.geometry import Point

# Suppress warnings
import warnings
warnings.filterwarnings('ignore')


def setup_output_dir():
    """Create outputs directory if it doesn't exist."""
    output_dir = Path(__file__).parent / "outputs"
    output_dir.mkdir(exist_ok=True)
    return output_dir


def initialize_duckdb():
    """Initialize DuckDB with spatial extension."""
    print("Initializing DuckDB with spatial extension...")
    con = duckdb.connect(':memory:')
    con.install_extension('spatial')
    con.load_extension('spatial')
    con.install_extension('httpfs')
    con.load_extension('httpfs')
    print(f"✓ DuckDB {duckdb.__version__} initialized with spatial extension")
    return con


def load_populated_places():
    """Load Natural Earth populated places data."""
    print("\nFetching Natural Earth Populated Places data...")
    json_url = 'https://raw.githubusercontent.com/martynafford/natural-earth-geojson/master/10m/cultural/ne_10m_populated_places.json'
    
    response = requests.get(json_url, timeout=30)
    response.raise_for_status()
    data = response.json()
    
    if 'features' in data:
        features = data['features']
        rows = []
        for feature in features:
            props = feature['properties']
            coords = feature['geometry']['coordinates']
            props['geometry'] = Point(coords[0], coords[1])
            rows.append(props)
        gdf_places = gpd.GeoDataFrame(rows, crs='EPSG:4326')
    else:
        df = pd.DataFrame(data)
        geometry = [Point(xy) for xy in zip(df['longitude'], df['latitude'])]
        gdf_places = gpd.GeoDataFrame(df, geometry=geometry, crs='EPSG:4326')
    
    print(f"✓ Loaded {len(gdf_places)} populated places")
    return gdf_places


def prepare_places_data(gdf_places):
    """Clean and prepare places data."""
    places = gdf_places[['NAME', 'POP_MAX', 'SOV0NAME', 'geometry']].copy()
    places.columns = ['name', 'population', 'country', 'geometry']
    places['latitude'] = places.geometry.y
    places['longitude'] = places.geometry.x
    places['population'] = places['population'].fillna(places['population'].median())
    places_df = places.drop(columns=['geometry']).copy()
    print(f"✓ Prepared {len(places_df)} populated places")
    return places_df


def create_duckdb_table(con, places_df):
    """Create DuckDB table from places data."""
    con.register('places_df_view', places_df)
    con.execute("""
        CREATE OR REPLACE TABLE places AS
        SELECT * FROM places_df_view
    """)
    print("✓ Created 'places' table in DuckDB")
    return con


def get_visualization_data(con):
    """Query data for visualization."""
    query_viz = """
    SELECT 
        name,
        country,
        population,
        latitude,
        longitude,
        CASE 
            WHEN population > 10000000 THEN 'Megacity'
            WHEN population > 1000000 THEN 'Large City'
            WHEN population > 100000 THEN 'Medium City'
            ELSE 'Small City'
        END as category
    FROM places
    WHERE population > 0 AND latitude IS NOT NULL AND longitude IS NOT NULL
    ORDER BY population DESC
    """
    viz_data = con.execute(query_viz).fetchdf()
    print(f"✓ Prepared {len(viz_data)} places for visualization")
    return viz_data


def create_demographic_map(viz_data, output_dir):
    """Create the demographic map with ScatterplotLayer."""
    print("\nCreating demographic map (ScatterplotLayer)...")
    
    # Define color scheme based on category
    category_color_map = {
        'Megacity': [231, 76, 60],      # Red
        'Large City': [243, 156, 18],   # Orange
        'Medium City': [52, 152, 219],  # Blue
        'Small City': [149, 165, 166]   # Gray
    }
    
    viz_data['color'] = viz_data['category'].map(category_color_map)
    viz_data['radius'] = 50 + (np.log(viz_data['population']) / np.log(viz_data['population'].max())) * 300
    viz_data['geometry'] = viz_data.apply(
        lambda row: Point(row['longitude'], row['latitude']), axis=1
    )
    
    viz_gdf = gpd.GeoDataFrame(viz_data, geometry='geometry', crs='EPSG:4326')
    color_array = np.array(viz_gdf['color'].tolist(), dtype=np.uint8)
    radius_array = viz_gdf['radius'].values
    
    layer = ScatterplotLayer.from_geopandas(
        viz_gdf,
        get_fill_color=color_array,
        get_radius=radius_array,
        radius_min_pixels=2,
        radius_max_pixels=20,
        opacity=0.8,
        pickable=True,
        auto_highlight=True,
    )
    
    m = Map(
        layers=[layer],
        view_state={'latitude': 20, 'longitude': 0, 'zoom': 2},
        height=700,
    )
    
    output_path = output_dir / 'day17-demographic-map.html'
    m.to_html(str(output_path), title='Global Urban Population Centers')
    print(f"✓ Saved demographic map to {output_path}")
    
    return viz_data


def create_density_heatmap(viz_data, output_dir):
    """Create the density heatmap with H3HexagonLayer."""
    print("\nCreating density heatmap (H3HexagonLayer)...")
    
    hex_resolution = 4
    
    def lat_lon_to_h3(lat, lon):
        try:
            return h3.latlng_to_cell(lat, lon, hex_resolution)
        except:
            return None
    
    viz_data['h3_id'] = viz_data.apply(
        lambda row: lat_lon_to_h3(row['latitude'], row['longitude']), 
        axis=1
    )
    
    # Aggregate by hexagon
    hex_agg = viz_data.groupby('h3_id').agg({
        'population': 'sum',
        'latitude': 'mean',
        'longitude': 'mean',
        'name': 'count'
    }).reset_index()
    hex_agg.columns = ['h3_id', 'total_pop', 'center_lat', 'center_lon', 'num_cities']
    hex_agg = hex_agg.dropna(subset=['h3_id'])
    hex_agg = hex_agg.sort_values('total_pop', ascending=False)
    
    print(f"✓ Aggregated data into {len(hex_agg)} H3 hexagons")
    
    # Normalize population for color mapping
    hex_agg['log_pop'] = np.log1p(hex_agg['total_pop'])
    p5 = hex_agg['log_pop'].quantile(0.05)
    p95 = hex_agg['log_pop'].quantile(0.95)
    hex_agg['pop_normalized'] = ((hex_agg['log_pop'] - p5) / (p95 - p5)).clip(0, 1)
    
    # Apply RdBu_r colormap
    cmap = plt.cm.RdBu_r
    hex_agg['color'] = hex_agg['pop_normalized'].apply(
        lambda x: [int(c * 255) for c in cmap(x)[:3]]
    )
    
    hex_df = hex_agg[['h3_id', 'num_cities', 'total_pop', 'color']].copy()
    color_array = np.array(hex_df['color'].tolist(), dtype=np.uint8)
    
    hex_layer = H3HexagonLayer.from_pandas(
        hex_df,
        get_hexagon=hex_df['h3_id'],
        get_fill_color=color_array,
        opacity=0.7,
        pickable=True,
        auto_highlight=True,
        filled=True,
    )
    
    m_heat = Map(
        layers=[hex_layer],
        view_state={'latitude': 20, 'longitude': 0, 'zoom': 2},
        height=700,
    )
    
    output_path = output_dir / 'day17-density-heatmap.html'
    m_heat.to_html(str(output_path), title='Global Population Density Heatmap')
    
    # Add legend to HTML
    min_pop_actual = int(np.expm1(p5))
    max_pop_actual = int(np.expm1(p95))
    avg_pop_actual = int(hex_agg['total_pop'].mean())
    
    gradient_stops = []
    for i in [0, 0.25, 0.5, 0.75, 1.0]:
        color = cmap(i)
        gradient_stops.append(f"rgb({int(color[0]*255)}, {int(color[1]*255)}, {int(color[2]*255)}) {int(i*100)}%")
    gradient_css = ", ".join(gradient_stops)
    
    legend_html = f'''
<div style="position: fixed; 
            bottom: 20px; right: 20px; width: 240px; 
            background-color: white; border: 2px solid #333; z-index: 9999; 
            font-size: 12px; padding: 15px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;">
    <b style="font-size: 14px; margin-bottom: 10px; display: block;">Population Density</b>
    <div style="height: 25px; width: 100%; background: linear-gradient(to right, {gradient_css}); 
        border: 1px solid #999; margin: 10px 0; border-radius: 3px;"></div>
    <div style="display: flex; justify-content: space-between; font-size: 10px; color: #666; margin-bottom: 8px;">
        <span style="text-align: left; font-weight: 600;">Low<br>{min_pop_actual:,}</span>
        <span style="text-align: right; font-weight: 600;">High<br>{max_pop_actual:,}</span>
    </div>
    <div style="margin-top: 10px; padding-top: 10px; border-top: 1px solid #ddd; font-size: 11px;">
        <b style="color: #333;">Total Population per Hexagon</b>
        <div style="margin-top: 6px; font-size: 10px; color: #666; line-height: 1.5;">
            Each hexagon represents aggregated population from all cities within that H3 cell (resolution 4, ~6,000 km²).<br><br>
            <b>Range:</b> {min_pop_actual:,} - {max_pop_actual:,} people<br>
            <b>Average:</b> {avg_pop_actual:,} people per hexagon
        </div>
    </div>
</div>
'''
    
    with open(output_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    if '</body>' in html_content:
        html_content = html_content.replace('</body>', legend_html + '</body>')
    else:
        html_content = html_content.replace('</html>', legend_html + '</html>')
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"✓ Saved density heatmap to {output_path}")


def print_statistics(con):
    """Print summary statistics."""
    print("\n" + "="*70)
    print("GLOBAL URBAN POPULATION ANALYSIS")
    print("="*70)
    
    global_stats = con.execute("""
    SELECT 
        COUNT(*) as total_places,
        SUM(population) as total_urban_pop,
        AVG(population) as avg_city_pop,
        MIN(population) as min_pop,
        MAX(population) as max_pop
    FROM places
    WHERE population > 0
    """).fetchdf()
    
    print(f"Total places:        {global_stats['total_places'].iloc[0]:,}")
    print(f"Total urban pop:     {global_stats['total_urban_pop'].iloc[0]:,.0f}")
    print(f"Average city pop:    {global_stats['avg_city_pop'].iloc[0]:,.0f}")
    print(f"Min population:      {global_stats['min_pop'].iloc[0]:,.0f}")
    print(f"Max population:      {global_stats['max_pop'].iloc[0]:,.0f}")
    
    print("\n" + "="*70)
    print("TOP 10 COUNTRIES BY URBAN POPULATION")
    print("="*70)
    
    top_countries = con.execute("""
    SELECT 
        country,
        COUNT(*) as num_cities,
        SUM(population) as total_pop
    FROM places
    WHERE population > 0
    GROUP BY country
    ORDER BY total_pop DESC
    LIMIT 10
    """).fetchdf()
    
    for idx, row in top_countries.iterrows():
        print(f"{idx+1:2d}. {row['country']:20s} | Cities: {row['num_cities']:3.0f} | Pop: {row['total_pop']:15,.0f}")


def main():
    """Main entry point."""
    print("="*70)
    print("Day 17: Lonboard + DuckDB Spatial Visualization")
    print("Generating HTML maps...")
    print("="*70)
    
    output_dir = setup_output_dir()
    con = initialize_duckdb()
    
    # Load and prepare data
    gdf_places = load_populated_places()
    places_df = prepare_places_data(gdf_places)
    con = create_duckdb_table(con, places_df)
    
    # Get visualization data
    viz_data = get_visualization_data(con)
    
    # Create maps
    viz_data = create_demographic_map(viz_data, output_dir)
    create_density_heatmap(viz_data, output_dir)
    
    # Print statistics
    print_statistics(con)
    
    print("\n" + "="*70)
    print("✓ Day 17 map generation complete!")
    print("="*70)
    print(f"\nOutput files:")
    print(f"  1. {output_dir / 'day17-demographic-map.html'}")
    print(f"  2. {output_dir / 'day17-density-heatmap.html'}")


if __name__ == '__main__':
    main()

