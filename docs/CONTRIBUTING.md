# Contributing

## 🤝 Contributing

Contributions are welcome! Areas where help is needed:

- **New Inverter Support**: Modbus register mappings
- **Feature Enhancements**: Additional monitoring capabilities
- **Documentation**: Translations, setup guides
- **Testing**: Validation with different hardware configurations

### Development Process
1. Fork the repository
2. Create a feature branch (`git checkout -b feature/new-inverter-support`)
3. Make your changes with proper testing
4. Update documentation as needed
5. Submit a pull request with detailed description

### Standards

[AGENTS.md](../AGENTS.md) and [pv_inverter/AGENTS.md](../pv_inverter/AGENTS.md) hold the project rules. They apply to people and AI agents alike.

### Changing a Register, Scale or Bit

Behaviour differs between inverter models and firmware versions. Check [docs/firmware](firmware/README.md) first, then include in the pull request:

- inverter model and MAIN firmware version
- raw register value
- value shown on the inverter screen at the same moment
