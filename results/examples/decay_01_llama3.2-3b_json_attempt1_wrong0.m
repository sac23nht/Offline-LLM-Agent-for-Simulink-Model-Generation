model = 'm';
new_system(model);
add_block('simulink/Continuous/Integrator', [model '/Integ']);
set_param([model '/Integ'], 'InitialCondition', '1');
add_block('simulink/Math Operations/Gain', [model '/Gain']);
set_param([model '/Gain'], 'Gain', '-2');
add_block('simulink/Sinks/To Workspace', [model '/Out']);
set_param([model '/Out'], 'VariableName', 'y', 'SaveFormat', 'Array');
add_line(model, 'Integ/1', 'Gain/1');
add_line(model, 'Gain/1', 'Integ/1');
set_param(model, 'StopTime', '1.0');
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
