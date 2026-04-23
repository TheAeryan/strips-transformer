

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b4)
(ontable b2)
(on b3 b2)
(ontable b4)
(on b5 b1)
(on b6 b5)
(ontable b7)
(clear b3)
(clear b6)
(clear b7)
)

(:goal
(and
(on b1 b6)
(on b3 b2)
(on b4 b7)
(on b6 b4))
)
)


