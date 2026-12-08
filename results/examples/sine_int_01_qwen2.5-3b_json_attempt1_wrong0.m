model = 'm';
new_system(model);
add_block('simulink/Sources/Sine Wave', [model '/Sine']);
set_param([model '/Sine'], 'Amplitude', '1', 'Frequency', '1', 'Phase', '0', 'Bias', '0');
add_block('simulink/Continuous/Integrator', [model '/Integ']);
set_param([model '/Integ'], 'InitialCondition', '0');
add_block('simulink/Sinks/To Workspace', [model '/Out']);
set_param([model '/Out'], 'VariableName', 'y', 'SaveFormat', 'Array');
add_line(model, 'Sine/1', 'Integ/1');
set_param(model, 'StopTime', '3.14159265');
sim(model);


if ~exist('y','var')
    vars = whos;
    for k = 1:numel(vars)
        if strcmp(vars(k).class, 'Simulink.SimulationOutput')
            try
                o = eval(vars(k).name);
                y = o.get('y');
                break
            catch
            end
        end
    end
end
if exist('y','var')
    save('result.mat','y');
end
