"""Modeling: national district table → demand model → H3 cells of Trujillo.

Pure functions over pandas/geopandas, so they can be tested and explored without a
database. Pipeline steps in `nawi.pipeline` read the processed files and write the results
to PostGIS.
"""
