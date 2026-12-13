libs = ['sklearn', 'xgboost', 'lightgbm', 'tensorflow', 'torch', 'hmmlearn', 'statsmodels', 'scipy']
for lib in libs:
    try:
        mod = __import__(lib)
        ver = getattr(mod, '__version__', 'ok')
        print(f'{lib}: {ver}')
    except ImportError:
        print(f'{lib}: NOT INSTALLED')
