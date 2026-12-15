from jove.StateNameSanitizers import dot_san_str


def dot_node_attrs_end(graph_description, node):
    """Index of the ']' closing `node`'s attribute list in a dot source, or -1.

    The dot source carries SANITIZED state names, because that is what
    DotBashers wrote into it (dot_san_str strips the braces, quotes and
    spaces of a set-valued name, so "{'A', 'B', 'I'}" is drawn as A_B_I).
    The animators, however, hold the machine's OWN names.  Searching the
    source with an unsanitized name finds nothing, and splicing attributes
    at the resulting -1 used to put them after the digraph's closing brace,
    which made dot reject the entire graph:

        Error: <stdin>: syntax error in line 30 near 'fontcolor'

    So: sanitize before searching, and report -1 honestly so the caller can
    skip a node that genuinely is not drawn rather than corrupt the graph.
    """
    start = graph_description.find('\t{} ['.format(dot_san_str(node)))
    return -1 if start == -1 else graph_description.find(']', start)


special = {'[': '&#91;',
           ']': '&#93;',
           '{': '&#123;',
           '}': '&#125;',
           '(': '&#40;',
           ')': '&#41;',
           '<': '&#8249;',
           '>': '&#8250;',
           '\'': '&#39;',
           '\'\'': '&#39;&#39;',
           '"': '&#34'}


def replace_special(line):
    """
    Replaces every instance of the characters in 'special' with their corresponding HTML code

    :param line: A string
    :return: A string
    """
    for k in special.keys():
        line = line.replace(k, special[k])
    return line


def set_graph_color(graph_description, color):
    """
    Sets the color of graph using the graphviz color option which is applied first.
    If subsequent nodes or edges also set a color option these will take precedence.

    :param graph_description: A source string of a graphviz digraph
    :param color: A color name or HTML color code
    :return: A graphviz digraph source
    """
    place = graph_description.find(']', graph_description.find('graph')) + 1
    graph_description = graph_description[
              :place] + '\n\tnode [fontcolor="{}" fillcolor=white color="{}" style=filled];\n\tedge [color="{}" fontcolor="{}"];'.format(
        color, color, color, color) + graph_description[place:]
    return graph_description


def set_graph_size(graph_description, dim):
    """
    Sets the maximum width/height using the graphviz size option. The graph is shrunk until
    the width and height are less than dim while maintaining the aspect ratio of the graph

    :param graph_description: A source string of a graphviz digraph
    :param dim: The maximum width and height of the graph in inches
    :return: A graphviz digraph source
    """
    # set the size of the whole graph
    place = graph_description.find(']', graph_description.find('graph'))
    graph_description = graph_description[:place] + ' size={}'.format(dim) + graph_description[place:]
    return graph_description


def set_graph_label(graph_description, message, color='black', location='t'):
    """
    Adds a label to the graph at location.

    :param graph_description: A source string of a graphviz digraph
    :param message: A string to display as part of the graph
    :param color: A color for the label
    :param location: A string indicating the desired location of message. Valid args: 't', 'b'
    :return: A graphviz digraph source
    """
    place = graph_description.find(']', graph_description.find('graph')) + 1
    graph_description = graph_description[:place] \
                        + '\n\tlabelloc="{}";'.format(location) \
                        + '\n\tlabel=< <font color="{}"><b>{}</b></font>>;'.format(color, message) \
                        + graph_description[place:]
    return graph_description


def reformat_edge_labels(graph_description, additional=''):
    """
    Replaces the graph edge labels with HTML-like labels which support substring coloration

    :param graph_description: A source string of a graphviz digraph
    :param additional: A string of additional node arguments and their values
    :return: A graphviz digraph source
    """
    # For each edge in the graph
    edge_pos = graph_description.find('->')
    while edge_pos != -1:
        # extract the next label
        label_start = graph_description.find('=', edge_pos) + 1
        label_end = graph_description.find('"]\n', label_start) + 1
        label = graph_description[label_start:label_end]
        # replace special characters and split into list of labels
        label = label.strip('"')
        label = label.strip(' ')
        label = replace_special(label)
        label_list = label.split('\n')
        # create an HTML-like label from the list of labels
        replacement = '<'
        for elem in range(len(label_list)):
            replacement += ' {}'.format(label_list[elem].strip())
            if elem != len(label_list)-1:
                replacement += '<br/>'
        replacement += '>'
        replacement += additional
        # splice the new label into the graph
        graph_description = graph_description[:label_start] + replacement + graph_description[label_end:]
        edge_pos = graph_description.find('->', label_end)
    # return the graph which has had all edge labels replaced
    return graph_description


def color_nodes(graph_description, node_set, color):
    """
    Changes the color of each node in node_set

    :param graph_description: A source string of a graphviz digraph
    :param node_set: A set of node names
    :param color: The color to set the nodes
    :return: A graphviz digraph source
    """
    for node in node_set:
        place = dot_node_attrs_end(graph_description, node)
        if place == -1:
            continue
        graph_description = graph_description[:place] \
                            + ' fontcolor=white fillcolor="{}" style=filled'.format(color) \
                            + graph_description[place:]
    return graph_description


def style_nodes(graph_description, node_set, color, dest_node=None, alt_style='dashed'):
    """
    Changes the color of each node in node_set

    :param graph_description: A source string of a graphviz digraph
    :param node_set: A set of node names
    :param color: The color to set the nodes
    :param dest_node: A node name
    :param alt_style: A graphviz node style (e.g. 'dashed')
    :return: A graphviz digraph source
    """
    for node in node_set:
        place = dot_node_attrs_end(graph_description, node)
        if place == -1:
            continue
        if dest_node is not None and node is not dest_node:
            graph_description = graph_description[:place] \
                                + ' fontcolor="{}" fillcolor=white color="{}" style={} penwidth=1'.format(color, color, alt_style) \
                                + graph_description[place:]
        else:
            graph_description = graph_description[:place] \
                                + ' fontcolor="{}" color="{}" fillcolor=white style=filled penwidth=2'.format(color, color) \
                                + graph_description[place:]
    return graph_description


def write_feed_source(left, center, right, max_width):
    """
    Generates a graphviz digraph source description using HTML-like labels with the specified styling

    :param left: A string
    :param center: A string
    :param right: A string
    :param max_width: A float specifying the maximum width to draw the digraph in inches
    :return: A graphviz digraph source
    """
    feed_string = 'digraph {{\n\tgraph [rankdir=LR size={}];'.format(max_width)
    feed_string += '\n\tnode [fontsize=12 width=0.35 shape=plaintext];'
    feed_string += '\n\tfeed [label=< <table border="0" cellborder="1" cellspacing="0" cellpadding="8"><tr>'
    feed_string += '<td>{}</td>'.format(left)
    feed_string += '<td width="16">{}</td>'.format(center)
    feed_string += '<td>{}</td>'.format(right)
    feed_string += '</tr></table>>];\n}'

    return feed_string
