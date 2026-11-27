Self-replicating factory
========================

The simulation entry point is ``self_replicating_factory_sim``.
The log viewer is ``factory_console``.

Run ``python3 factory_console.py`` after a simulation writes
``factory_simulation_log.json``. ``python3 factory_console.py --serve``
opens the clickable page on ``127.0.0.1:8765``. The page reads the log.
It does not step the factory.
The module-input charts in the README are ``factory_module_dependencies.png``
and ``factory_input_matrix.png``.

.. toctree::
   :maxdepth: 1

This build does not call ``Factory.run_simulation``.
